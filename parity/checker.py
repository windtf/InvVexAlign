#!/usr/bin/env python3
"""Run the authors' own checker on the comparisons, and say what the runs show.

    python3 parity/checker.py prepare            start their image, build the checker, lay out its inputs
    python3 parity/checker.py run [CASE...]      launch cases one after another, public ones first
    python3 parity/checker.py collect            seal finished launches and rebuild attempts/ledger.json
    python3 parity/checker.py check              judge the sealed launches again, change nothing

Every launch gets a folder of its own under .tools/parity/checker/attempts, named after its
time, case and series. When it has ended, ``collect`` packs the folder into attempts/ and
never touches the pack again. The ledger holds only what follows from the packs.

The series ``main`` is one core, one hour and 12,000,000 KiB of address space. A launch with
another budget needs another series name, and never counts for the main one.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import hashlib
import io
import json
import lzma
import os
import pathlib
import re
import shlex
import subprocess
import sys
import tarfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

import contracts
import importer

HERE = pathlib.Path(__file__).resolve().parent
WORK = HERE.parent / ".tools" / "parity" / "checker"
PACKS = HERE / "attempts"
LEDGER = PACKS / "ledger.json"
#: What identity.sh prints for the checker that the pinned revision builds.
IDENTITY = HERE / "checker" / "identity.txt"
CONTAINER = "invexalign-checker"
IMAGE = json.loads((HERE / "toolchain.json").read_text())["clang"]["image"]


@dataclass(frozen=True)
class Budget:
    seconds: int
    #: Address space, in units of 1024 bytes. What a run really occupies is measured apart from it.
    kilobytes: int


MAIN = Budget(3600, 12_000_000)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------ launching


def _docker(*arguments: str) -> int:
    return subprocess.run(["docker", *arguments]).returncode


def _inside(*command: str) -> int:
    return _docker("exec", CONTAINER, "su", "equivalence", "-c", shlex.join(command))


def prepare() -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    WORK.chmod(0o777)  # the image has its own user
    mounts = ("--volume", f"{WORK}:/work", "--volume", f"{HERE / 'checker'}:/scripts:ro", "--volume", f"{HERE / 'binaries'}:/binaries:ro")
    if _docker("run", "--detach", "--init", "--name", CONTAINER, "--network", "none", *mounts, "--entrypoint", "sleep", IMAGE, "infinity"):
        return 1
    return _inside("bash", "/scripts/prepare.sh", importer.REVISION)


def inputs(name: str, folder: pathlib.Path) -> dict[str, pathlib.Path]:
    """The files that the command for a case reads: the path in the command, and where the file is."""
    place = {"tsvc": "TSVC"}.get(contracts.family(name), name)
    found = {}
    for path in contracts.reference_files(name).values():
        made_here = HERE / "checker" / "tests" / f"{pathlib.PurePath(path).name}.xz"
        source = folder / place / path
        if place == "TSVC" and path.startswith("testcases/") and not source.exists():
            source.parent.mkdir(exist_ok=True)
            source.write_bytes(lzma.decompress(made_here.read_bytes()))
        found[path] = source
    return found


def launch(name: str, series: str, budget: Budget, core: int) -> pathlib.Path:
    """One run of one case, in a new folder. The script in the image does the measuring."""
    if (series == "main") != (budget == MAIN):
        raise SystemExit(f"checker: the series main has the budget {MAIN}, and no other series has it")
    began = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    folder = WORK / "attempts" / f"{began}-{name}-{series}"
    files = folder / "files"
    files.mkdir(parents=True)
    digests = {}
    for path, source in inputs(name, WORK / "inputs").items():
        contents = source.read_bytes()
        digests[path] = _sha256(contents)
        kept = WORK / "store" / digests[path]
        if not kept.exists():
            kept.parent.mkdir(exist_ok=True)
            kept.write_bytes(contents)
            kept.chmod(0o444)
        (files / path).parent.mkdir(parents=True, exist_ok=True)
        os.link(kept, files / path)
    command = contracts.reference_command(name)
    case = contracts.contract(name)

    def said(*command: str) -> str:
        return subprocess.run(command, capture_output=True, text=True, check=True).stdout

    host = json.loads(said("docker", "inspect", CONTAINER, "--format", "{{json .HostConfig}}"))

    request = {
        "attempt": folder.name,
        "case": name,
        "series": series,
        "contract": {"version": case.version, "sha256": case.digest},
        "search": contracts.search(name).effective(),
        "command": command,
        "budget": dataclasses.asdict(budget),
        "core": core,
        "inputs": digests,
        "image": IMAGE,
        "container": {"memory": host["Memory"], "memory and swap": host["MemorySwap"], "cores": host["CpusetCpus"] or "all"},
        "source": {
            "revision": said("git", "-C", str(HERE), "rev-parse", "HEAD").strip(),
            "patch sha256": _sha256(said("git", "-C", str(HERE), "diff", "HEAD", "--", ".").encode()),
        },
    }
    (folder / "request.json").write_text(json.dumps(request, indent=2) + "\n")
    (folder / "command").write_text(shlex.join(command) + "\n")
    (folder / "inputs.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in digests.items()))
    folder.chmod(0o777)
    _inside("bash", "/scripts/attempt.sh", f"/work/attempts/{folder.name}", str(budget.seconds), str(budget.kilobytes), str(core))
    return folder


def order() -> list[str]:
    """All cases, the public ones first."""
    public = [*contracts.SEED["examples"], *contracts.SEED["public"]]
    return [*public, *(name for name in contracts.names() if name not in public)]


# ------------------------------------------------------------------- sealing


def read_folder(folder: pathlib.Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}


def pack(files: Mapping[str, bytes]) -> bytes:
    """The records of one launch as one file. The same records always give the same bytes."""
    whole = io.BytesIO()
    with tarfile.open(fileobj=whole, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in sorted(files):
            member = tarfile.TarInfo(name)
            member.size = len(files[name])
            tar.addfile(member, io.BytesIO(files[name]))
    return lzma.compress(whole.getvalue(), preset=6)


def unpack(data: bytes) -> dict[str, bytes]:
    found = {}
    with tarfile.open(fileobj=io.BytesIO(lzma.decompress(data))) as tar:
        for member in tar:
            if not member.isfile() or "/" in member.name or member.name in found:
                raise Contradiction(f"the pack holds an unexpected member {member.name!r}")
            found[member.name] = tar.extractfile(member).read()  # type: ignore[union-attr]
    return found


# ------------------------------------------------------------------- judging


class Contradiction(ValueError):
    """The records of a launch are incomplete, altered, or do not fit together."""


def _need(condition: object, problem: str) -> None:
    if not condition:
        raise Contradiction(problem)


def usage(text: str) -> dict:
    """What GNU time wrote about a run."""
    found: dict = {"exit status": None, "signal": None}
    for line in text.splitlines():
        name, _, value = line.strip().rpartition(": ")
        if name.startswith("Elapsed (wall clock)"):
            seconds = 0.0
            for part in value.split(":"):
                seconds = 60 * seconds + float(part)
            found["wall seconds"] = round(seconds, 2)
        elif name in ("User time (seconds)", "System time (seconds)"):
            found[name.split()[0].lower() + " seconds"] = float(value)
        elif name == "Maximum resident set size (kbytes)":
            found["peak resident kB"] = int(value)
        elif name == "Major (requiring I/O) page faults":
            found["major page faults"] = int(value)
        elif name == "Exit status":
            found["exit status"] = int(value)
        elif match := re.match(r"Command terminated by signal (\d+)", line):
            found["signal"] = int(match[1])
    return found


def _peaks(samples: str) -> dict:
    """The largest address space of one process, and the most swap in use, from the samples taken every five seconds."""
    columns: dict[str, int] = {"VmPeak": 0, "VmSwap": 0}
    header, *rows = samples.splitlines() or [""]
    places = {name: n for n, name in enumerate(header.split())}
    for row in rows:
        fields = row.split()
        for name in columns:
            if len(fields) == len(places):
                columns[name] = max(columns[name], int(fields[places[name]]))
    return {"peak address space kB, sampled": columns["VmPeak"], "peak swap kB, sampled": columns["VmSwap"]}


def _limit(text: str, name: str) -> tuple[str, str]:
    match = re.search(rf"^{re.escape(name)}\s+(\S+)\s+(\S+)", text, re.MULTILINE)
    _need(match, f"the record of the limits has no line for {name!r}")
    assert match
    return match[1], match[2]


def code(assembly: str) -> list[str]:
    """Labels and instructions of a file in the notation of the authors' tools."""
    rows = (re.sub(r"\s*#.*", "", row).strip() for row in assembly.splitlines())
    return [row for row in rows if row and not re.match(r"\.(text|globl|type|size)\b", row)]


def _identity(text: str) -> str:
    """The description of the checker, without the line for the kernel of the host."""
    return "".join(f"{row}\n" for row in text.splitlines() if not row.startswith("kernel: "))


_NO_MEMORY = re.compile(r"out of memory|bad_alloc|cannot allocate memory", re.IGNORECASE)


def judge(files: Mapping[str, bytes], loaded: Mapping[str, bytes]) -> dict:
    """What one launch shows.

    ``loaded`` are the input files by path. The result has a ``state``, and an ``answer`` only
    if the checker ended normally with exactly one. Records that are missing, altered or at odds
    with each other give ``invalid_evidence``, whatever the log says.
    """
    try:
        return _judge(files, loaded)
    except (Contradiction, KeyError, ValueError, lzma.LZMAError) as problem:
        missing = f"no record {problem}" if isinstance(problem, KeyError) else str(problem)
        return {"state": "invalid_evidence", "reason": missing}


def _judge(files: Mapping[str, bytes], loaded: Mapping[str, bytes]) -> dict:
    seal = dict(reversed(line.split("  ", 1)) for line in files["complete"].decode().splitlines())
    _need(seal.keys() == files.keys() - {"complete"}, "the seal does not list exactly the records that are there")
    for name, digest in seal.items():
        _need(_sha256(files[name]) == digest, f"the record {name!r} was changed after the run")
    text = {name: data.decode(errors="replace") for name, data in files.items() if not name.endswith(".xz")}
    request = json.loads(text["request.json"])
    _need(text["command"].strip() == shlex.join(request["command"]), "the command that ran is not the one that was asked for")
    if "blocked" in text:
        _need("started" not in text, text["blocked"].strip())
        return {"state": "blocked_before_start", "reason": text["blocked"].strip()}

    asked = "".join(f"{digest}  {path}\n" for path, digest in request["inputs"].items())
    _need(text["inputs.sha256"] == asked, "the inputs that were checked are not the ones that were asked for")
    for when in ("inputs.before", "inputs.after"):
        _need(text[when].split("\n")[:-1] == [f"{path}: OK" for path in request["inputs"]], f"{when} does not confirm every input")
    for path, digest in request["inputs"].items():
        _need(_sha256(loaded[path]) == digest, f"the file {path} is not the one that was loaded")
    _need(_identity(text["identity"]) == _identity(IDENTITY.read_text()), "another build of the checker ran")

    budget = Budget(**request["budget"])
    space = str(1024 * budget.kilobytes)
    _need(_limit(text["limits"], "Max address space") == (space, space), "the address space was not limited as asked")
    core = re.search(r"^Cpus_allowed_list:\s+(\S+)$", text["cpus"], re.MULTILINE)
    _need(core and core[1] == str(request["core"]), "the run was not restricted to the one core that was asked for")
    began, ended = (datetime.datetime.fromisoformat(text[name].strip()) for name in ("started", "finished"))
    measured = usage(text["time"])
    wall = measured["wall seconds"]
    _need(abs((ended - began).total_seconds() - wall) < 30, "the times of the run contradict each other")

    log = lzma.decompress(files["stdout.xz"]).decode(errors="replace")
    complaint = lzma.decompress(files["stderr.xz"]).decode(errors="replace")
    status = int(text["status"])
    found = {
        "exit status": status,
        "started": text["started"].strip(),
        "finished": text["finished"].strip(),
        "limits": {"address space kB": budget.kilobytes, "seconds": budget.seconds, "core": request["core"]},
        **{name: value for name, value in measured.items() if name != "exit status" and value is not None},
        **_peaks(text["memory"]),
    }
    answers = re.findall(r"^Equivalent: (.*)$", log, re.MULTILINE)
    rows = [row for row in log.splitlines() if row.strip()]
    last = rows[-1].strip() if rows else ""
    said = [row for row in complaint.splitlines() if row.strip()]

    if not answers and not rows:
        return {"state": "crashed", "reason": f"no output, then status {status}: {' '.join(said[-1:])}", **found}
    log_facts = importer.read_log(log.splitlines())
    _need(log_facts.get("checker revision", "").startswith(importer.REVISION), "the log is from another revision of the checker")
    for side, role in (("left", "--target"), ("right", "--rewrite")):
        path = request["command"][request["command"].index(role) + 1]
        _need(log_facts.get(side) == code(loaded[path].decode()), f"the log shows other code than {path}")

    if status in (124, 137) and wall >= budget.seconds - 1:
        _need(not answers, "the log has an answer, but the run was stopped at its limit")
        return {"state": "timed_out", "reason": f"stopped after {budget.seconds} seconds", **found}
    if status == 0:
        _need(measured["exit status"] == 0 and measured["signal"] is None, "the exit status is recorded in two ways")
        _need(len(answers) == 1 and last == f"Equivalent: {answers[0]}", "the run ended normally, but its log does not end with one answer")
        _need(answers[0] in ("yes", "no"), f"the log ends with an unknown answer {answers[0]!r}")
        graph = {"automaton": log_facts["automaton"]} if "automaton" in log_facts else {}
        return {"state": "finished", "answer": "equivalent" if answers[0] == "yes" else "not_proved", **found, **graph}
    _need(not answers, f"the log has an answer, but the exit status is {status}")
    peak = found["peak address space kB, sampled"]
    how = f"signal {measured['signal']}" if measured["signal"] else f"exit status {status}"
    detail = f"{how}, {peak:,} of {budget.kilobytes:,} kB of address space in use at the last sample. {' '.join(said[-1:])}".strip()
    # The checker does not always say why it stops. A crash next to the limit is the limit.
    memory = _NO_MEMORY.search(complaint) or _NO_MEMORY.search("\n".join(rows[-20:])) or peak >= 0.9 * budget.kilobytes
    return {"state": "out_of_memory" if memory else "crashed", "reason": detail, **found}


# ------------------------------------------------------------------ the ledger


def loaded_inputs(name: str) -> dict[str, bytes]:
    return {path: source.read_bytes() for path, source in inputs(name, WORK / "inputs").items()}


def entry(files: Mapping[str, bytes], packed: bytes) -> dict:
    """The row of the ledger for one sealed launch."""
    request = json.loads(files["request.json"])
    name = request["case"]
    found = judge(files, loaded_inputs(name))
    return {
        "attempt": request["attempt"],
        "case": name,
        "series": request["series"],
        "contract": request["contract"],
        **found,
        "inputs": request["inputs"],
        "identity sha256": _sha256(files.get("identity", b"")),
        "record sha256": _sha256(packed),
    }


def eligible(row: Mapping) -> bool:
    """Whether a launch counts as the run of its case in the main series: the budget, and the theorem and files of today."""
    limits = {"address space kB": MAIN.kilobytes, "seconds": MAIN.seconds}
    current = {path: _sha256(data) for path, data in loaded_inputs(row["case"]).items()}
    return (
        row["series"] == "main"
        and row["state"] in ("finished", "timed_out", "out_of_memory", "crashed")
        and {key: row["limits"][key] for key in limits} == limits
        and row["inputs"] == current
    )


def summary(rows: Iterable[Mapping]) -> dict:
    """The main series by case. The first launch that counts is the one that is reported."""
    main: dict[str, dict] = {}
    for row in sorted(rows, key=lambda row: row["attempt"]):
        if row["case"] not in main and eligible(row):
            main[row["case"]] = {"attempt": row["attempt"], "state": row["state"], "answer": row.get("answer")}
    missing = [name for name in contracts.names() if name not in main]
    return {"attempted": len(main), "pending": missing, "main": {name: main[name] for name in contracts.names() if name in main}}


def ledger() -> dict:
    rows = []
    for path in sorted(PACKS.glob("*.tar.xz")):
        data = path.read_bytes()
        rows.append(entry(unpack(data), data))
    return {"schema": 1, "summary": summary(rows), "attempts": rows}


def collect() -> int:
    """Pack what has ended and has no pack yet, then write the ledger."""
    PACKS.mkdir(exist_ok=True)
    for folder in sorted((WORK / "attempts").iterdir()):
        target = PACKS / f"{folder.name}.tar.xz"
        if (folder / "complete").exists() and not target.exists():
            target.write_bytes(pack(read_folder(folder)))
    found = ledger()
    if LEDGER.exists():
        before = {row["attempt"]: row["record sha256"] for row in json.loads(LEDGER.read_text())["attempts"]}
        after = {row["attempt"]: row["record sha256"] for row in found["attempts"]}
        if changed := sorted(name for name in before if after.get(name) != before[name]):
            sys.exit(f"checker: sealed launches were changed or removed: {', '.join(changed)}")
    LEDGER.write_text(json.dumps(found, indent=2) + "\n")
    return show(found)


def show(found: Mapping) -> int:
    for row in found["attempts"]:
        answer = row.get("answer") or row.get("reason", "")
        print(f"checker: {row['attempt']:44} {row['state']:20} {row.get('wall seconds', '-')!s:>8} s  {answer}")
    totals = found["summary"]
    print(f"checker: main series, {totals['attempted']} of {len(contracts.names())} attempted, {len(totals['pending'])} pending")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("prepare", "run", "collect", "check"))
    parser.add_argument("names", nargs="*", metavar="CASE")
    parser.add_argument("--series", default="main")
    parser.add_argument("--seconds", type=int, default=MAIN.seconds)
    parser.add_argument("--memory", type=int, default=MAIN.kilobytes, metavar="KB", help="address space for one run")
    parser.add_argument("--core", type=int, default=(os.cpu_count() or 1) - 1, help="the one core that a run may use")
    options = parser.parse_args()
    if options.action == "prepare":
        return prepare()
    if options.action == "run":
        for name in options.names or order():
            folder = launch(name, options.series, Budget(options.seconds, options.memory), options.core)
            files = read_folder(folder)
            found = judge(files, loaded_inputs(name))
            print(f"checker: {folder.name:44} {found['state']:20} {found.get('answer') or found.get('reason', '')}", flush=True)
        return 0
    if options.action == "collect":
        return collect()
    found = ledger()
    show(found)
    if found != json.loads(LEDGER.read_text()):
        print("checker: attempts/ledger.json does not follow from the sealed launches")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
