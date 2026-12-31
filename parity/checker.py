#!/usr/bin/env python3
"""Run the authors' own checker on the comparisons, and say what the runs show.

    python3 parity/checker.py prepare            start their image, build the checker, lay out its inputs (needs Docker)
    python3 parity/checker.py run CASE...        launch these cases, one after another
    python3 parity/checker.py run --pending      launch every case that has no result in the main series yet, public ones first
    python3 parity/checker.py lost NAME REASON   say of a launch that something outside it cut it off
    python3 parity/checker.py collect            pack the launches that have ended and rebuild attempts/ledger.json
    python3 parity/checker.py publish            put the launches of the ledger into attempts/published.json for good
    python3 parity/checker.py check              judge the sealed launches again, change nothing

Every launch gets a folder of its own under .tools/parity/checker/attempts, named after its
time, case and series. When it has ended, ``collect`` packs the folder into attempts/ and
never touches the pack again. If anything is at the place of a new pack already, it stays as it
is, and ``collect`` stops. The ledger holds only what follows from the packs. A launch that was
cut off, by a restart of the machine for example, is packed too. It has no answer and does not
count, and everybody can see that it happened.

Which launch a pack is of, the request inside it says. Its file has to have the same name, and no
two packs may be of one launch. Nobody could tell which of the two is the right one. So collect,
check, publish and run look at this first. If it is wrong anywhere, they stop, change nothing, and
name the files.

The packs cannot say which ones are missing. That is what attempts/published.json is for. It names every
launch that was published, how it ended, and the digest of its pack, and frozen.json has the digest of the
file. So nobody can take a launch out, change it, or put an earlier one before it without a word.

The series ``main`` is one core, one hour and 12,000,000 KiB of address space. A launch with
another budget needs another series name, and never counts for the main one.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import functools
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
import listing
import success

from invexalign.bundle import read_json

HERE = pathlib.Path(__file__).resolve().parent
WORK = HERE.parent / ".tools" / "parity" / "checker"
PACKS = HERE / "attempts"
LEDGER = PACKS / "ledger.json"
INPUTS = HERE / "checker" / "inputs"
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
    """Start the image, build the checker, and extract its inputs again from the pinned images."""
    WORK.mkdir(parents=True, exist_ok=True)
    WORK.chmod(0o777)  # the image has its own user
    mounts = ("--volume", f"{WORK}:/work", "--volume", f"{HERE / 'checker'}:/scripts:ro", "--volume", f"{HERE / 'binaries'}:/binaries:ro")
    if _docker("run", "--detach", "--init", "--name", CONTAINER, "--network", "none", *mounts, "--entrypoint", "sleep", IMAGE, "infinity"):
        return 1
    if _inside("bash", "/scripts/prepare.sh", importer.REVISION):
        return 1
    files = sorted(path.relative_to(INPUTS) for path in INPUTS.rglob("*.s"))
    changed = [path for path in files if (WORK / "inputs" / path).read_bytes() != (INPUTS / path).read_bytes()]
    print(f"checker: {len(files)} functions extracted, {len(changed)} differ from checker/inputs")
    return 1 if changed else 0


@functools.cache
def _contents(folder: str, path: str) -> bytes | None:
    """An input file, or ``None`` if it is one of the large test files that only the authors' repository has."""
    if path == "rodata":
        return (HERE / "sources" / folder / path).read_bytes()
    if (packed := INPUTS / folder / f"{path}.xz").exists():
        return lzma.decompress(packed.read_bytes())
    return (INPUTS / folder / path).read_bytes() if path.endswith(".s") else None


def inputs(name: str) -> dict[str, bytes | None]:
    """The files that the command for a case reads, by their path in the command."""
    folder = {"tsvc": "TSVC"}.get(contracts.family(name), name)
    return {path: _contents(folder, path) for path in contracts.reference_files(name).values()}


def digests(name: str) -> dict[str, str]:
    """The hash of every input of a case. For the large test files it is the one that the import recorded."""
    known = json.loads((HERE / "tests" / "index.json").read_text())
    return {path: known[name]["source sha256"] if data is None else _sha256(data) for path, data in inputs(name).items()}


def launch(name: str, series: str, budget: Budget, core: int) -> pathlib.Path:
    """One run of one case, in a new folder. The script in the image does the measuring."""
    if (series == "main") != (budget == MAIN):
        raise SystemExit(f"checker: the series main has the budget {MAIN}, and no other series has it")
    began = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    folder = WORK / "attempts" / f"{began}-{name}-{series}"
    files = folder / "files"
    files.mkdir(parents=True)
    wanted = digests(name)
    for path, contents in inputs(name).items():
        kept = WORK / "store" / wanted[path]
        if not kept.exists():
            kept.parent.mkdir(exist_ok=True)
            kept.write_bytes((WORK / "inputs" / name / path).read_bytes() if contents is None else contents)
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
        "inputs": wanted,
        "image": IMAGE,
        "container": {"memory": host["Memory"], "memory and swap": host["MemorySwap"], "cores": host["CpusetCpus"] or "all"},
        "source": {
            "revision": said("git", "-C", str(HERE), "rev-parse", "HEAD").strip(),
            "patch sha256": _sha256(said("git", "-C", str(HERE), "diff", "HEAD", "--", ".").encode()),
        },
    }
    (folder / "request.json").write_text(json.dumps(request, indent=2) + "\n")
    (folder / "command").write_text(shlex.join(command) + "\n")
    (folder / "inputs.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in wanted.items()))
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
    """The most that any one process used, from the samples taken every five seconds.

    This includes the helpers that the checker starts and does not wait for. GNU time misses those.
    """
    names = {"VmPeak": "peak address space kB, sampled", "VmHWM": "peak resident kB, sampled", "VmSwap": "peak swap kB, sampled"}
    header, *rows = samples.splitlines() or [""]
    places = {name: n for n, name in enumerate(header.split())}
    fields = [found for row in rows if len(found := row.split()) == len(places)]
    return {what: max((int(found[places[name]]) for found in fields), default=0) for name, what in names.items()}


def _limit(text: str, name: str) -> tuple[str, str]:
    match = re.search(rf"^{re.escape(name)}\s+(\S+)\s+(\S+)", text, re.MULTILINE)
    _need(match, f"the record of the limits has no line for {name!r}")
    assert match
    return match[1], match[2]


def _identity(text: str) -> str:
    """The description of the checker, without the line for the kernel of the host."""
    return "".join(f"{row}\n" for row in text.splitlines() if not row.startswith("kernel: "))


SUSPECTED = "no memory left. It was close to its limit, and said nothing about the reason"
_NO_MEMORY = re.compile(r"out of memory|bad_alloc|cannot allocate memory", re.IGNORECASE)


def judge(files: Mapping[str, bytes]) -> dict:
    """What one launch shows.

    The result has a ``state``, and an ``answer`` only if the checker ended normally with exactly
    one. Records that are missing, altered or at odds with each other give ``invalid_evidence``,
    whatever the log says.
    """
    try:
        return _judge(files)
    except (Contradiction, KeyError, ValueError, lzma.LZMAError) as problem:
        missing = f"no record {problem}" if isinstance(problem, KeyError) else str(problem)
        return {"state": "invalid_evidence", "reason": missing}


#: How attempt.sh starts the checker. The first one belongs to the first trial.
STARTS = (
    'echo $$ > ../pid; cat /proc/self/limits > ../limits; grep -E "^(Cpus_allowed_list|NoNewPrivs)" /proc/self/status > ../cpus; exec "$@"',
    'echo $$ > ../pid; cat /proc/self/limits > ../limits; grep Cpus_allowed_list /proc/self/status > ../cpus; exec "$@"',
)


def _asked_the_right_question(request: Mapping) -> None:
    """Hold a request against the comparison. The contract, the inputs and the pinned image say what it had to be, and the records do not."""
    name = request["case"]
    _need(name in contracts.names(), f"there is no comparison {name!r}")
    _need(contracts.recorded(name, request["contract"]), "the run was about another contract than the one of this comparison")
    _need(request["command"] == contracts.reference_command(name), "the command is not the one that the contract calls for")
    _need(request["search"] == contracts.search(name).effective(), "the settings of the search are not the ones for this comparison")
    _need(request["inputs"] == digests(name), "the run loaded other files than the ones that belong to the case")
    _need(request["image"] == IMAGE, "the run was in another image")
    main = Budget(**request["budget"]) == MAIN
    _need(main == (request["series"] == "main"), f"the series {request['series']!r} has a budget that does not belong to it")
    _need(re.fullmatch(rf"\d{{8}}T\d{{6}}Z-{re.escape(name)}-{re.escape(request['series'])}", request["attempt"]), "the attempt has the name of another one")


def _did_what_was_asked(request: Mapping, text: Mapping[str, str]) -> None:
    """Hold what ran against the request: what GNU time was given, and which program had the process that was measured."""
    budget = request["budget"]
    before = ["timeout", "--kill-after=60", str(budget["seconds"]), "taskset", "-c", str(request["core"]), "bash", "-c"]
    [line] = [row for row in text["time"].splitlines() if row.startswith("\tCommand being timed: ")]
    expected = [f'\tCommand being timed: "{" ".join([*before, start, "checker", *request["command"]])}"' for start in STARTS]
    _need(line in expected, "the command that was measured is not the one that was asked for")
    header, *rows = [row.split() for row in text["memory"].splitlines()]
    seen = {row[header.index("name")] for row in rows if row[header.index("pid")] == text["pid"].strip()}
    # The kernel keeps the first 15 letters of a name. Until the checker takes over, the process is a shell.
    _need(seen - {"bash"} == {request["command"][0][:15]}, f"the process that was measured ran {', '.join(sorted(seen)) or 'nothing'}")


def _judge(files: Mapping[str, bytes]) -> dict:
    if "recorder" in (request := json.loads(files["request.json"])):
        return _judge_early(request, files)
    if "lost" in files:
        _need("complete" not in files, "the launch has a seal, so nothing cut it off")
        _asked_the_right_question(request)
        return {"state": "interrupted", "reason": files["lost"].decode().strip()}
    seal = dict(reversed(line.split("  ", 1)) for line in files["complete"].decode().splitlines())
    _need(seal.keys() == files.keys() - {"complete"}, "the seal does not list exactly the records that are there")
    for name, digest in seal.items():
        _need(_sha256(files[name]) == digest, f"the record {name!r} was changed after the run")
    text = {name: data.decode(errors="replace") for name, data in files.items() if not name.endswith(".xz")}
    _need(text["command"].strip() == shlex.join(request["command"]), "the command that ran is not the one that was asked for")
    _asked_the_right_question(request)
    if "blocked" in text:
        _need("started" not in text, text["blocked"].strip())
        return {"state": "blocked_before_start", "reason": text["blocked"].strip()}

    asked = "".join(f"{digest}  {path}\n" for path, digest in request["inputs"].items())
    _need(text["inputs.sha256"] == asked, "the inputs that were checked are not the ones that were asked for")
    for when in ("inputs.before", "inputs.after"):
        _need(text[when].split("\n")[:-1] == [f"{path}: OK" for path in request["inputs"]], f"{when} does not confirm every input")
    _need(_identity(text["identity"]) == _identity(IDENTITY.read_text()), "another build of the checker ran")

    budget = Budget(**request["budget"])
    space = str(1024 * budget.kilobytes)
    _need(_limit(text["limits"], "Max address space") == (space, space), "the address space was not limited as asked")
    core = re.search(r"^Cpus_allowed_list:\s+(\S+)$", text["cpus"], re.MULTILINE)
    _need(core and core[1] == str(request["core"]), "the run was not restricted to the one core that was asked for")
    _did_what_was_asked(request, text)
    began, ended = (datetime.datetime.fromisoformat(text[name].strip()) for name in ("started", "finished"))
    measured = usage(text["time"])
    wall = measured["wall seconds"]
    _need(abs((ended - began).total_seconds() - wall) < 30, "the times of the run contradict each other")
    _need(wall < budget.seconds + 90, "the run took longer than its limit allows")

    log, complaint = (lzma.decompress(files[f"{name}.xz"]).decode(errors="replace") for name in ("stdout", "stderr"))
    found = {
        "exit status": int(text["status"]),
        "started": text["started"].strip(),
        "finished": text["finished"].strip(),
        "limits": {"address space kB": budget.kilobytes, "seconds": budget.seconds, "core": request["core"]},
        **{name: value for name, value in measured.items() if name != "exit status" and value is not None},
        **_peaks(text["memory"]),
    }
    shown: dict = {}
    if log.strip():
        facts = importer.read_log(log.splitlines())
        _need(facts.get("checker revision", "").startswith(importer.REVISION), "the log is from another revision of the checker")
        for side, role in (("left", "--target"), ("right", "--rewrite")):
            path = request["command"][request["command"].index(role) + 1]
            contents = inputs(request["case"])[path]
            _need(contents and facts.get(side) == list(listing.read_extracted(contents.decode()).rows), f"the log shows other code than {path}")
        # Seed 0 asks for a random one, and the log says which one it was.
        seeds = re.findall(r"^Seeding with (\d+)$", log, re.MULTILINE)
        _need(len(seeds) == 1, "the log does not say with which seed it began")
        shown = {"seed": {"asked": request["search"]["seed"], "used": int(seeds[0])}}
    # The samples are seconds apart, and miss the last growth before a crash. What was resident is part of the address space.
    peak = max(found["peak address space kB, sampled"], measured["peak resident kB"])
    ending = _ending(log, complaint, budget, measured, peak, int(text["status"]))
    if ending.get("answer") == "equivalent":
        ending |= {"proof": _proof(request, facts, log)}
    return ending | shown | found


def _proof(request: Mapping, facts: Mapping, log: str) -> dict:
    """What the log shows for its answer. The proof has to be complete, and about the theorem that was asked for."""
    try:
        proof = success.read(log.splitlines())
        success.check(proof)
        success.through(proof, facts["left"], facts["right"])
        success.about(proof, contracts.settings(request["command"]))
    except success.Incomplete as problem:
        raise Contradiction(f"the log says that the programs are equivalent, but {problem}") from problem
    return success.counts(proof)


def _ending(log: str, complaint: str, budget: Budget, measured: Mapping, peak: int, status: int) -> dict:
    """How a run ended: with an answer, at a limit, or in a crash. An answer counts only at the end of a normal run."""
    answers = re.findall(r"^Equivalent: (.*)$", log, re.MULTILINE)
    rows = [row.strip() for row in log.splitlines() if row.strip()]
    said = [row.strip() for row in complaint.splitlines() if row.strip()]
    if status in (124, 137) and measured["wall seconds"] >= budget.seconds - 1:
        _need(not answers, "the log has an answer, but the run was stopped at its limit")
        return {"state": "timed_out", "reason": f"stopped after {budget.seconds} seconds"}
    if status == 0:
        _need(measured["exit status"] == 0 and measured["signal"] is None, "the exit status is recorded in two ways")
        _need(len(answers) == 1 and rows[-1] == f"Equivalent: {answers[0]}", "the run ended normally, but its log does not end with one answer")
        _need(answers[0] in ("yes", "no"), f"the log ends with an unknown answer {answers[0]!r}")
        facts = importer.read_log(log.splitlines())
        graph = {"automaton": facts["automaton"]} if "automaton" in facts else {}
        return {"state": "finished", "answer": "equivalent" if answers[0] == "yes" else "not_proved", **graph}
    _need(not answers, f"the log has an answer, but the exit status is {status}")
    how = f"signal {measured['signal']}" if measured["signal"] else f"exit status {status}"
    detail = f"{how}, at most {peak:,} of {budget.kilobytes:,} kB in use. {' '.join(said[-1:])}".strip()
    if _NO_MEMORY.search(complaint) or _NO_MEMORY.search("\n".join(rows[-20:])):
        return {"state": "out_of_memory", "reason": detail}
    # The checker does not always say why it stops. A crash next to the limit looks like the limit, but nothing shows it.
    suspected = {"suspected": SUSPECTED} if peak >= 0.9 * budget.kilobytes else {}
    return {"state": "crashed", "reason": detail, **suspected}


#: What run_case.sh, which came before attempt.sh, did not write down.
EARLY = ("the core", "the limits in force", "the inputs at the start", "the identity of the checker", "a seal")


def _judge_early(request: Mapping, files: Mapping[str, bytes]) -> dict:
    """A launch from before attempt.sh. Too much is unknown about it to count, whatever its series is called."""
    if "interrupted" in request:
        return {"state": "interrupted", "reason": request["interrupted"], "not recorded": list(EARLY)}
    log = lzma.decompress(files["stdout.xz"]).decode(errors="replace")
    measured = usage(files["time"].decode())
    budget = Budget(**request["budget"])
    # Address space was not sampled then. What was resident is at most as much.
    ending = _ending(log, files["stderr"].decode(errors="replace"), budget, measured, measured["peak resident kB"], int(files["status"]))
    times = {name: files[name].decode().strip() for name in ("started", "finished")}
    limits = {"address space kB, as asked": budget.kilobytes, "seconds, as asked": budget.seconds}
    usage_ = {name: value for name, value in measured.items() if name != "exit status" and value is not None}
    return {**ending, "exit status": int(files["status"]), **times, "limits": limits, **usage_, "not recorded": list(EARLY)}


# ---------------------------------------------------- which launch a pack is of


def _table(text: str, name: str) -> dict:
    """What one of the files about the launches says. If it says something twice, a reader could see the other one, so it says nothing."""
    try:
        return read_json(text, name)
    except ValueError as problem:
        raise SystemExit(f"checker: {problem}") from problem


@dataclass(frozen=True)
class Sealed:
    """One pack: what its file is called, its bytes, the records in it, and the launch that they are of."""

    file: str
    data: bytes
    records: Mapping[str, bytes]
    attempt: str


def stored() -> dict[str, bytes]:
    """Every pack, under the name that its file really has. One whose name ends with .TAR.XZ is a pack with a wrong name, and not something else."""
    return {path.name: path.read_bytes() for path in sorted(PACKS.glob("*")) if path.name.lower().endswith(".tar.xz")}


def identified(packs: Mapping[str, bytes]) -> list[Sealed]:
    """The packs with their launches, if each is of another launch and its file is called after it. Otherwise nothing may use any of them.

    Only the request inside a pack says which launch it is of. Two packs of one launch can differ, and then each table would pick
    one of them in its own way. So this comes first, whatever the files are called, and even if they are the same.
    """
    found, wrong = [], []
    claims: dict[str, list[str]] = {}
    for name, data in packs.items():
        try:
            records = unpack(data)
            attempt = read_json(records["request.json"].decode(), "request.json")["attempt"]
            _need(isinstance(attempt, str) and attempt, "the attempt in request.json is not a name")
        except (KeyError, TypeError, ValueError, lzma.LZMAError, tarfile.TarError) as problem:
            wrong.append(f"{name} does not say which launch it is of: {problem!r}")
        else:
            found.append(Sealed(name, data, records, attempt))
            claims.setdefault(attempt, []).append(name)
    wrong += [f"duplicate attempt ID {attempt} in {' and '.join(files)}" for attempt, files in claims.items() if len(files) > 1]
    if not wrong:
        names = [(one.file, one.attempt, f"{one.attempt}.tar.xz") for one in found]
        wrong = [f"archive filename mismatch: {file} holds the launch {attempt}, so it has to be {name}" for file, attempt, name in names if file != name]
    if wrong:
        raise SystemExit("\n".join(f"checker: {problem}" for problem in wrong))
    return found


def install(name: str, data: bytes) -> None:
    """Write a new pack to its place, if nothing is there. Otherwise this stops, and whatever is there stays as it is.

    Only the file system knows whether a place is free, and only at the moment when it makes the file. A look beforehand does
    not help. Somebody else can write a file right after it, and where capitals do not count, two names are one file. Nothing
    is removed here, either, because nobody can tell for sure whose file that would be.
    """
    launch = name.removesuffix(".tar.xz")
    try:
        with (PACKS / name).open("xb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
    except FileExistsError:
        raise SystemExit(f"checker: {launch} is not packed, because its place is taken. Whatever is at {name} stays as it is") from None
    except OSError as problem:
        raise SystemExit(f"checker: {launch} is not packed: {problem}. If {name} is there now, it is a part of a pack, and has to go first") from problem


# ------------------------------------------------------------------ the ledger


def _since(name: str, identity: Mapping) -> dict:
    """Which contract the comparison has today, and which rules it puts into other words than the one that a run was made for."""
    if name not in contracts.names():
        return {}
    then, now = contracts.recorded(name, identity), contracts.contract(name)
    if then in (None, now):
        return {}
    return {"contract today": {"version": now.version, "sha256": now.digest}, "reworded since": contracts.reworded(then, now)}


def entry(files: Mapping[str, bytes], packed: bytes) -> dict:
    """The row of the ledger for one sealed launch."""
    request = json.loads(files["request.json"])
    name = request["case"]
    found = judge(files)
    return {
        "attempt": request["attempt"],
        "case": name,
        "series": request["series"],
        "contract": request["contract"],
        **_since(name, request["contract"]),
        **found,
        "inputs": request["inputs"],
        "identity sha256": _sha256(files.get("identity", b"")),
        "record sha256": _sha256(packed),
    }


def at_odds(files: Mapping[str, bytes], one: Sealed) -> list[str]:
    """What the folder of a launch says in another way than its pack. If only one of the two has a record, that says nothing against the other."""
    both = {name: files.get(name, data) for name, data in one.records.items()}
    if both == one.records:
        return []
    row = entry(one.records, one.data)
    try:
        other = entry(both, one.data)
    except (KeyError, TypeError, ValueError):
        return ["what was asked for"]
    return [key for key in {**row, **other} if row.get(key) != other.get(key)]


def eligible(row: Mapping) -> bool:
    """Whether a launch counts as the run of its case in the main series: the budget, and the theorem and files of today."""
    return (
        row["series"] == "main"
        and row["state"] in ("finished", "timed_out", "out_of_memory", "crashed")
        and "not recorded" not in row
        and (row["limits"]["address space kB"], row["limits"]["seconds"]) == (MAIN.kilobytes, MAIN.seconds)
        and row["inputs"] == digests(row["case"])
    )


def summary(rows: Iterable[Mapping], published: Iterable[str] = ()) -> dict:
    """The main series by case. The first launch that counts is the one that is reported, and one that nobody has published comes last."""
    main: dict[str, dict] = {}
    known = set(published)
    for row in sorted(rows, key=lambda row: (row["attempt"] not in known, row["attempt"])):
        if row["case"] not in main and eligible(row):
            main[row["case"]] = {"attempt": row["attempt"], "state": row["state"], "answer": row.get("answer")}
    missing = [name for name in contracts.names() if name not in main]
    return {"attempted": len(main), "pending": missing, "main": {name: main[name] for name in contracts.names() if name in main}}


def ledger() -> dict:
    """What follows from the packs. There is no ledger if two are of one launch, or if a launch that was published is not among them as it was."""
    sealed, listed = identified(stored()), published()
    rows = [entry(one.records, one.data) for one in sealed]
    if wrong := changed(rows, listed):
        raise SystemExit("\n".join(f"checker: {problem}" for problem in wrong))
    return {"schema": 1, "summary": summary(rows, listed), "attempts": rows}


# --------------------------------------------------------------- the inventory

#: What a launch keeps for good. Its pack has everything else, and the digest is that of the pack.
KEPT = ("case", "series", "state", "answer", "record sha256")


def kept(row: Mapping) -> dict:
    return {key: row[key] for key in KEPT if row.get(key) is not None}


def published() -> dict[str, dict]:
    """Every launch that was published, by its name. It has to be the file whose digest is in frozen.json."""
    path, pins = PACKS / "published.json", PACKS.parent / "frozen.json"
    pinned = _table(pins.read_text(), pins.name).get("attempts") if pins.is_file() else None
    data = path.read_bytes() if path.is_file() else None
    if (_sha256(data) if data is not None else None) != pinned:
        raise SystemExit("checker: attempts/published.json is not the file that frozen.json names. The last commit that changed both has the right ones")
    return _table(data.decode(), path.name)["attempts"] if data is not None else {}


def changed(rows: Iterable[Mapping], listed: Mapping[str, Mapping]) -> list[str]:
    """The launches that were published and are gone, or are not what they were."""
    there = {row["attempt"]: kept(row) for row in rows}
    found = []
    for name, said in listed.items():
        if name not in there:
            found.append(f"{name} was published, and its pack is gone")
        elif other := sorted(key for key in {*said, *there[name]} if said.get(key) != there[name].get(key)):
            found.append(f"{name} is not what was published: {', '.join(other)}")
    return found


def publish() -> int:
    """Put every launch of the ledger into the inventory. It only grows, and only at its end."""
    found, before = ledger(), published()
    if found != _table(LEDGER.read_text(), LEDGER.name):
        raise SystemExit("checker: attempts/ledger.json does not follow from the sealed launches")
    new = [row for row in found["attempts"] if row["attempt"] not in before]
    # A launch is packed once it has ended. One that began before others were published was left out then, and nobody said so.
    if before and (late := [row["attempt"] for row in new if row["attempt"] < max(before)]):
        raise SystemExit(f"checker: {', '.join(late)} began before the last launch that was published, and was not there then")
    rows = {**before, **{row["attempt"]: kept(row) for row in new}}
    data = (json.dumps({"schema": 1, "attempts": dict(sorted(rows.items()))}, indent=1) + "\n").encode()
    (PACKS / "published.json").write_bytes(data)
    pins = PACKS.parent / "frozen.json"
    pins.write_text(json.dumps({**(_table(pins.read_text(), pins.name) if pins.is_file() else {}), "attempts": _sha256(data)}, indent=1) + "\n")
    print(f"checker: {len(rows)} launches are published, {len(new)} of them new")
    return 0


def lost(name: str, reason: str) -> int:
    """Close the records of a launch that never ended."""
    folder = WORK / "attempts" / name
    if not (folder / "request.json").exists():
        sys.exit(f"checker: there is no launch {name}")
    if (folder / "complete").exists():
        sys.exit(f"checker: {name} has ended, and its records say how")
    (folder / "lost").write_text(f"{reason}\n")
    return 0


def collect() -> int:
    """Pack what has ended and has no pack yet, then write the ledger. The packs, the folders and the old ledger have to agree before a pack is written."""
    PACKS.mkdir(exist_ok=True)
    there, new, contrary = stored(), {}, []
    sealed = {one.file: one for one in identified(there)}
    for folder in sorted((WORK / "attempts").iterdir()):
        name = f"{folder.name}.tar.xz"
        if not (folder / "complete").exists() and not (folder / "lost").exists():
            print(f"checker: {folder.name:44} has not ended")
            continue
        records = read_folder(folder)
        if name not in there:
            new[name] = pack(records)
        elif other := at_odds(records, sealed[name]):
            contrary.append(f"checker: {folder.name} has a pack already, and its folder on this machine says something else about {', '.join(other)}")
    every = identified({**there, **new})
    if LEDGER.exists():
        after = {(one.attempt, _sha256(one.data)) for one in every}
        before = _table(LEDGER.read_text(), LEDGER.name)["attempts"]
        if changed := sorted({row["attempt"] for row in before if (row["attempt"], row["record sha256"]) not in after}):
            sys.exit(f"checker: sealed launches were changed or removed: {', '.join(changed)}")
    if contrary:  # One of the two is not what ran, and nobody can tell which.
        sys.exit("\n".join(contrary))
    for name, data in new.items():
        install(name, data)
    found = ledger()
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
    parser.add_argument("action", choices=("prepare", "run", "lost", "collect", "publish", "check"))
    parser.add_argument("names", nargs="*", metavar="CASE", help="for lost: the name of the launch and the reason")
    parser.add_argument("--pending", action="store_true", help="resume the main series")
    parser.add_argument("--series", default="main")
    parser.add_argument("--seconds", type=int, default=MAIN.seconds)
    parser.add_argument("--memory", type=int, default=MAIN.kilobytes, metavar="KB", help="address space for one run")
    parser.add_argument("--core", type=int, default=(os.cpu_count() or 1) - 1, help="the one core that a run may use")
    options = parser.parse_args()
    if options.action == "prepare":
        return prepare()
    if options.action == "run":
        if bool(options.names) == options.pending:
            parser.error("run needs either the names of cases or --pending")
        # Also if somebody names the cases. A launch takes up to an hour, and nobody could collect it next to records that do not hold.
        waiting = set(ledger()["summary"]["pending"])
        for name in options.names or [name for name in order() if name in waiting]:
            folder = launch(name, options.series, Budget(options.seconds, options.memory), options.core)
            found = judge(read_folder(folder))
            print(f"checker: {folder.name:44} {found['state']:20} {found.get('answer') or found.get('reason', '')}", flush=True)
        return 0
    if options.action == "lost":
        if len(options.names) != 2:
            parser.error("lost needs the name of a launch and the reason")
        return lost(*options.names)
    if options.action in ("collect", "publish"):
        return collect() if options.action == "collect" else publish()
    found = ledger()
    show(found)
    if found != _table(LEDGER.read_text(), LEDGER.name):
        print("checker: attempts/ledger.json does not follow from the sealed launches")
        return 1
    if new := sorted({row["attempt"] for row in found["attempts"]} - set(published())):
        print(f"checker: not published yet: {', '.join(new)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
