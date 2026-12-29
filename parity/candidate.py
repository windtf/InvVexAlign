#!/usr/bin/env python3
"""Run InvVexAlign on the comparisons, and keep everything that a run leaves behind.

    python3 parity/candidate.py run CASE...                 these comparisons, one after another
    python3 parity/candidate.py run CASE --variant NAME     the same comparison with one program replaced
    python3 parity/candidate.py run --public | --paper      the twenty public comparisons, or all 59
    python3 parity/candidate.py recheck CASE...             check the attempts of these cases afresh
    python3 parity/candidate.py show                        judge every attempt, and change nothing
    python3 parity/candidate.py collect                     write down what every attempt shows, for the report, and pack them
    python3 parity/candidate.py check                       unpack them, judge them afresh, and compare with what was written down

An attempt is what a user would do, in a new process: ``aligncheck verify`` with the case file. The
tool keeps nothing from one process to the next, so every attempt starts cold. Nothing tells it which
answer is expected.

Each attempt gets a folder of its own under .tools/parity/candidate, named after its time, case and
series, and is never overwritten. What it shows is for judge.py to say, which believes nothing that
the folder says about itself. ``run``, ``show``, ``--pending`` and the ledger all ask the same judge.
plan.toml has the budgets, and says when a case gets a second attempt.

The attempts of a series count only if the series was frozen for exactly this version of the tool.
Otherwise a run goes to the series ``trial``. It works in the same way, and nothing reports it.

``collect`` writes one ledger per series, attempts/candidate/SERIES.json. An entry holds only for the
files, the frozen record and the rules that it was judged by. ``standing`` looks at all three again
whenever somebody asks what counts, and the report gets its answer from there.

The packed attempts of a large series are not next to the ledger, but on a branch of their own,
evidence/SERIES. ``check`` fetches those that are missing here, and takes a file only if it has the
digest that is in the ledger.
"""

from __future__ import annotations

import argparse
import datetime
import importlib.metadata
import io
import json
import os
import pathlib
import platform
import shlex
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence

import contracts
import judge
import series
from judge import DIFFERENT, EQUIVALENT, FINISHED, INVALID, RUNNING, UNCHECKED, UNKNOWN
from series import PLAN, ROOT, SOURCES, TRIAL, sha256

from invexalign import bundle
from invexalign.bundle import load_json
from invexalign.smtlib import operations

WORK = ROOT / ".tools" / "parity" / "candidate"
LEDGERS = pathlib.Path(__file__).resolve().parent / "attempts" / "candidate"
#: Where packed attempts are: next to their ledger, or in the work folder as long as nobody has published them.
PACKS = (LEDGERS, WORK / "packs")


# ------------------------------------------------------------------- running


def known(case: str, variant: str | None = None) -> str:
    """The name of a comparison. A name that nobody has defined is an error."""
    name = f"{case}-{variant}" if variant else case
    if case not in contracts.names():
        raise contracts.ContractError(f"there is no comparison {case!r}. parity/benchmarks.json lists the 59")
    if variant and (name not in contracts.variants() or contracts.parent(name) != case):
        there = [v.removeprefix(f"{case}-") for v in contracts.variants() if contracts.parent(v) == case]
        raise contracts.ContractError(f"{case} has no variant {variant!r}, only {', '.join(there) or 'the original'}")
    return name


def _process(pid: int) -> list[str]:
    """The command of a process, as the kernel knows it. Right after the start there may be nothing to read yet."""
    for _ in range(400):
        try:
            words = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().decode().split("\0")[:-1]
        except OSError:
            return []
        if words:
            return words
        time.sleep(0.005)
    return []


def measured(command: Sequence[str], log: pathlib.Path, environment: Mapping[str, str], seconds: int) -> dict:
    """Run a command to its end or to a time limit, and say what it used.

    Times and memory are what the kernel counts for the process and for all the processes that it
    waited for. The peak is that of the largest single process.
    """
    began = datetime.datetime.now(datetime.UTC)
    stopped = threading.Event()

    def stop() -> None:
        stopped.set()
        os.killpg(process.pid, signal.SIGKILL)

    with log.open("wb") as out:
        process = subprocess.Popen(
            command, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=dict(environment), cwd=ROOT, start_new_session=True
        )
        running = _process(process.pid)
        clock = threading.Timer(seconds, stop)
        clock.start()
        _, status, used = os.wait4(process.pid, 0)
        clock.cancel()
    process.returncode = os.waitstatus_to_exitcode(status)
    ended = datetime.datetime.now(datetime.UTC)
    return {
        "command": list(command),
        "process": running,
        "started": began.isoformat(timespec="milliseconds"),
        "wall seconds": round((ended - began).total_seconds(), 2),
        "processor seconds": round(used.ru_utime + used.ru_stime, 2),
        "peak memory of the largest process kB": used.ru_maxrss,
        "limit seconds": seconds,
        "stopped at the limit": stopped.is_set(),
        "exit status": process.returncode,
    }


def _said(*command: str) -> str:
    done = subprocess.run(command, capture_output=True, text=True, cwd=ROOT)
    return done.stdout.strip() if done.returncode == 0 else ""


def _machine() -> dict:
    model = next((line.partition(":")[2].strip() for line in _lines("/proc/cpuinfo") if line.startswith("model name")), platform.processor())
    memory = next((int(line.split()[1]) for line in _lines("/proc/meminfo") if line.startswith("MemTotal")), None)
    return {
        "system": f"{platform.system()} {platform.release()} {platform.machine()}",
        "processor": model,
        "processors that the run may use": len(os.sched_getaffinity(0)),
        "memory kB": memory,
        "load at the start": round(os.getloadavg()[0], 1),
        "python": platform.python_version(),
        "python program": sys.executable,
    }


def _lines(path: str) -> list[str]:
    try:
        return pathlib.Path(path).read_text().splitlines()
    except OSError:
        return []


def _shown(command: Sequence[str]) -> str:
    """A command as a user would type it."""
    text = shlex.join(command).replace(f"{ROOT}/", "")
    return text.replace(shlex.join([sys.executable, "-m", "invexalign.cli"]).replace(f"{ROOT}/", ""), "aligncheck")


def solver_here() -> pathlib.Path:
    from invexalign.solver import find_bitwuzla

    return pathlib.Path(find_bitwuzla().path).resolve()


def attempt(name: str, budget: str, frozen: Mapping, work: pathlib.Path = WORK, say: Callable[[str], None] = print) -> pathlib.Path:
    """One comparison from the case file to its evidence, in a new folder."""
    began = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    folder = work / "attempts" / f"{began}-{name}-{frozen['series']}"
    folder.mkdir(parents=True)
    judge.begin(folder)
    solver, limits = solver_here(), frozen["plan"]["budgets"][budget]
    today = series.now(frozen["series"])
    record = {
        "schema": 2,
        "attempt": folder.name,
        "series": frozen["series"],
        "frozen sha256": series.digest(frozen),
        "folder": str(folder),
        "budget": budget,
        # What is here, whatever the frozen record says. The judge compares the two.
        "comparison": today["comparisons"][name],
        "tool": {**today["tool"], "packages": {package: importlib.metadata.version(package) for package in today["tool"]["packages"]}},
        "solver": {"name": "bitwuzla", "version": _said(str(solver), "--version"), "sha256": sha256(solver.read_bytes())},
        "revision": {"commit": _said("git", "rev-parse", "HEAD"), "changed since": bool(_said("git", "status", "--porcelain", "--", "src", "parity"))},
        "machine": _machine(),
    }
    command = judge.command(frozen, name, limits, sys.executable, str(folder))
    kept = {key: os.environ[key] for key in ("HOME", "LANG", "TMPDIR") if key in os.environ}
    environment = {"PATH": "/usr/local/bin:/usr/bin:/bin", **kept, "PYTHONPATH": str(SOURCES), "INVEXALIGN_BITWUZLA": str(solver)}
    say(f"{folder.name}\n  $ {_shown(command)}")
    run = measured(command, folder / "verify.log", environment, limits["seconds"])
    manifest = folder / "bundle" / "manifest.json"
    record["run"] = {**run, "manifest sha256": sha256(manifest.read_bytes()) if manifest.is_file() else None}
    (folder / "record.json").write_text(json.dumps(record, indent=1) + "\n")
    judge.finish(folder)
    lines = (folder / "verify.log").read_text(errors="replace").strip().splitlines()
    verdict = next((line for line in lines if line.startswith((EQUIVALENT, DIFFERENT, UNKNOWN))), lines[-1] if lines else "")
    say(f"  exit status {run['exit status']} after {run['wall seconds']} s. {verdict[:150]}")
    say(f"  evidence: {folder.relative_to(ROOT) if folder.is_relative_to(ROOT) else folder}")
    return folder


def attempts(name: str | None = None, of: str | None = None, work: pathlib.Path = WORK) -> list[pathlib.Path]:
    """The attempts in the order of their start, also those that were cut off: all of them, or those of one comparison or series."""
    folder = work / "attempts"
    there = sorted(p for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []
    return [p for p in there if name in (None, judge.name_of(p)) and (of is None or p.name.endswith(f"-{of}"))]


# ------------------------------------------------------------------ the plan


def chosen(name: str) -> dict:
    """The record of a series, if it was frozen for this version of the tool. Otherwise a trial with what is here."""
    if name != TRIAL and (name != PLAN["series"] or series.path_of(name).is_file()):
        record = series.frozen(name)
        if other := series.problems(name):
            raise series.SeriesError(f"the series was frozen for something else than what is here: {', '.join(other)}")
        if series.of_this_tool(record):
            return record
    return series.now(TRIAL)


def judged(folder: pathlib.Path, frozen: Mapping, work: pathlib.Path = WORK, fresh: bool = False) -> dict:
    return judge.judge(folder, frozen, solver_here(), work / "checks", fresh)


def over(answer: Mapping, frozen: Mapping) -> bool:
    """Whether the plan has nothing more to try after such an attempt."""
    retry = frozen["plan"]["retry"]
    return answer["verdict"] not in retry["verdicts"] if answer["state"] == FINISHED else answer["state"] not in retry["states"]


def run(name: str, frozen: Mapping, work: pathlib.Path = WORK, say: Callable[[str], None] = print) -> dict:
    """Attempts with one budget after the other, until one settles the case."""
    answer: dict = {}
    for budget in frozen["plan"]["order"]:
        answer = judged(attempt(name, budget, frozen, work, say), frozen, work)
        say(f"  {answer['state']}: {answer.get('verdict') or answer['reason']}{', checked twice' if answer['state'] == FINISHED else ''}")
        if over(answer, frozen):
            break
    return answer


def decision(name: str, frozen: Mapping, answers: Iterable[tuple[str, str, Mapping]]) -> dict:
    """What the attempts of one comparison come to. Each has a name, a budget and an answer.

    The first one that counts is reported, in the order of the budgets and then of time. But two answers that contradict
    each other settle nothing, whatever came first.
    """
    entry, order = frozen["comparisons"][name], frozen["plan"]["order"]
    rows = sorted(answers, key=lambda row: (order.index(row[1]) if row[1] in order else len(order), row[0]))
    definite = {a["verdict"] for _, _, a in rows if a["state"] == FINISHED and a["verdict"] in (EQUIVALENT, DIFFERENT)}
    excluded = {attempt: why for attempt, _, a in rows if (why := _why_not(a, entry))}
    if len(definite) > 1:
        return {"counts": None, "why": "two attempts contradict each other", "excluded": excluded}
    first = next((attempt for attempt, _, a in rows if judge.counts(a, entry)), None)
    why = "" if first else excluded[rows[-1][0]] if rows else "no attempt"
    return {"counts": first, "why": why, "excluded": excluded}


def _why_not(answer: Mapping, entry: Mapping) -> str:
    """Why an attempt does not count, or nothing if it does."""
    if judge.counts(answer, entry):
        return ""
    if answer["state"] != FINISHED:
        return f"{answer['state']}: {answer['reason']}"
    if answer["verdict"] != entry["expected"]:
        return f"{answer['verdict']}: {answer['reason']}"
    if answer["assistance"] != series.AUTOMATIC:
        return f"the search was {answer['assistance']}"
    return judge.barred(entry)


def decided(names: Iterable[str], frozen: Mapping, work: pathlib.Path = WORK, fresh: bool = False) -> dict[str, dict]:
    """The decision about each of some comparisons, from the files of all their attempts."""
    found = {}
    for name in names:
        rows = [(p.name, _budget(p), judged(p, frozen, work, fresh)) for p in attempts(name, frozen["series"], work)]
        found[name] = decision(name, frozen, rows)
    return found


def _budget(folder: pathlib.Path) -> str:
    try:
        return str(load_json(folder / "record.json")["budget"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


# ---------------------------------------------------------------- the ledger


def ledger(frozen: Mapping, work: pathlib.Path = WORK, fresh: bool = False) -> dict:
    """What every attempt of a series shows, and what they come to. All of it is worked out from the files of the attempts."""
    rows, answers = [], {}
    for folder in attempts(of=frozen["series"], work=work):
        name, budget, answer = judge.name_of(folder), _budget(folder), judged(folder, frozen, work, fresh)
        rows.append({"attempt": folder.name, "comparison": name, "budget": budget, **answer, **_said_by(folder)})
        answers.setdefault(name, []).append((folder.name, budget, answer))
    return {
        "schema": 1,
        "series": frozen["series"],
        "frozen sha256": series.digest(frozen),
        "policy sha256": judge.policy(),
        "attempts": rows,
        "decisions": {name: decision(name, frozen, answers.get(name, [])) for name in frozen["comparisons"]},
    }


#: What a run says about itself, in an entry of the ledger. No decision rests on it.
SAID = ("commit", "used", "counters", "abstract operations", "kinds of facts", "never entered")


def _said_by(folder: pathlib.Path) -> dict:
    said: dict = {}
    try:
        record = load_json(folder / "record.json")
        run = {key: record["run"][key] for key in ("started", "wall seconds", "processor seconds", "peak memory of the largest process kB")}
        said |= {"commit": record["revision"]["commit"], "used": run}
        if (folder / "bundle" / "result.json").is_file():
            result = load_json(folder / "bundle" / "result.json")
            said |= {"counters": result["counters"], "abstract operations": abstract(folder / "bundle")}
            if result["verdict"] == EQUIVALENT:
                said |= {"kinds of facts": kinds_of_facts(folder / "bundle"), "never entered": never_entered(folder / "bundle")}
    except (OSError, ValueError, KeyError, TypeError):
        pass  # it says no more than this
    return said


def abstract(folder: pathlib.Path) -> list[str]:
    """The operations of both functions that a proof gives no meaning, only that equal operands give equal results. Without any, it is exact."""
    parties = bundle.read(folder).problem.parties
    return [operation.name for operation in operations(*(term for party in parties for term in party.function.terms))]


def kinds_of_facts(folder: pathlib.Path) -> dict[str, int]:
    """How many facts of each kind a proof rests on at its nodes. Memory that is equal but for some stores is a kind of its own."""
    kept = [fact for node in load_json(folder / "invariants.json")["nodes"].values() for fact in node["kept"]]
    return dict(sorted(Counter("pending stores" if " but for " in fact["text"] else fact["kind"] for fact in kept).items()))


def never_entered(folder: pathlib.Path) -> dict[str, list[str]]:
    """The blocks of both functions that are on no edge of a proof. The edges cover every run that the contract allows, so these can never run."""
    edges = load_json(folder / "alignment.json")["edges"]
    ways = {side: {block for edge in edges for block in edge[side]} for side in ("left", "right")}
    return {side: [block for block in load_json(folder / "functions" / f"{side}.json")["blocks"] if block not in ways[side]] for side in ways}


def pack(row: Mapping, work: pathlib.Path) -> bytes:
    """An attempt and the check that its answer rests on, as one file. The same files give the same bytes."""
    folders = [work / "attempts" / row["attempt"], *([work / "checks" / row["attempt"] / row["check"]] if "check" in row else [])]
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:xz", format=tarfile.PAX_FORMAT, preset=6) as out:
        for path in sorted(p for folder in folders for p in folder.rglob("*") if p.is_file()):
            entry = tarfile.TarInfo(path.relative_to(work).as_posix())
            entry.size, entry.mode = path.stat().st_size, 0o644
            with path.open("rb") as data:
                out.addfile(entry, data)
    return packed.getvalue()


def collect(frozen: Mapping, work: pathlib.Path = WORK, ledgers: pathlib.Path = LEDGERS, packs: pathlib.Path = PACKS[-1]) -> dict:
    """Judge every attempt of a series, pack it, and write the ledger."""
    found = ledger(frozen, work)
    if busy := [row["attempt"] for row in found["attempts"] if row["state"] == RUNNING]:
        raise series.SeriesError(f"{busy[0]} is still running")
    for folder in (ledgers, packs):
        folder.mkdir(parents=True, exist_ok=True)
    for row in found["attempts"]:
        data = pack(row, work)
        (packs / f"{row['attempt']}.tar.xz").write_bytes(data)
        row["pack"] = {"sha256": sha256(data), "bytes": len(data)}
    (ledgers / f"{frozen['series']}.json").write_text(json.dumps(found, indent=1) + "\n")
    return found


def _packed(row: Mapping, packs: Iterable[pathlib.Path]) -> bytes | None:
    """The packed file of an attempt, from the first folder that has it."""
    files = (folder / f"{row['attempt']}.tar.xz" for folder in packs)
    return next((f.read_bytes() for f in files if f.is_file()), None)


def fetch(name: str, ledgers: pathlib.Path = LEDGERS, packs: Sequence[pathlib.Path] = PACKS, remote: str = "origin", clone: pathlib.Path = ROOT) -> list[str]:
    """Get the packed attempts of a series that are missing here from their branch. The answer says which cannot be had."""
    if not (missing := [row for row in load_json(ledgers / f"{name}.json")["attempts"] if _packed(row, packs) is None]):
        return []
    branch, problems = f"evidence/{name}", []
    done = subprocess.run(["git", "fetch", "--quiet", remote, branch], capture_output=True, text=True, cwd=clone)
    if done.returncode:
        return [f"{len(missing)} packed files are missing here, and there is no branch {branch} to get them from: {done.stderr.strip()}"]
    packs[-1].mkdir(parents=True, exist_ok=True)
    for row in missing:
        file = f"{row['attempt']}.tar.xz"
        data = subprocess.run(["git", "cat-file", "blob", f"FETCH_HEAD:{file}"], capture_output=True, cwd=clone).stdout
        if sha256(data) == row["pack"]["sha256"]:
            (packs[-1] / file).write_bytes(data)
        else:
            problems.append(f"the branch {branch} does not have the {file} that was judged")
    return problems


def unpack(found: Mapping, work: pathlib.Path, packs: Iterable[pathlib.Path] = PACKS) -> list[str]:
    """Put the attempts of a ledger into a work folder. The answer says what keeps the others out.

    The check in a pack is there to be read. It stays packed, because the judge makes its own.
    """
    problems = []
    for row in found["attempts"]:
        if (data := _packed(row, packs)) is None:
            problems.append(f"{row['attempt']} has no packed file here")
        elif sha256(data) != row["pack"]["sha256"]:
            problems.append(f"the packed file of {row['attempt']} is not the one that was judged")
        else:
            with tarfile.open(fileobj=io.BytesIO(data)) as contents:
                mine = [member for member in contents if member.name.startswith(f"attempts/{row['attempt']}/")]
                contents.extractall(work, mine, filter="data")
    return problems


def compared(found: Mapping, again: Mapping) -> list[str]:
    """Where two ledgers do not say the same. When a check ran, and how an attempt is packed, is not part of it."""

    def essence(ledger: Mapping) -> dict:
        rows = {row["attempt"]: {k: v for k, v in row.items() if k not in ("check", "pack")} for row in ledger["attempts"]}
        return {**ledger, "attempts": rows}

    return series.differences(essence(found), essence(again))


def standing(name: str = PLAN["series"], ledgers: pathlib.Path = LEDGERS, packs: Iterable[pathlib.Path] = PACKS) -> dict:
    """What the attempts of a series come to today. The report shows this, and nothing else decides what counts in it.

    An entry of the ledger holds for the frozen record, the rules and the files that it was judged by. If one of these has
    changed, the attempt does not count until somebody judges it again. An attempt whose packed file is not in this checkout
    keeps its entry. ``check`` needs the file.
    """
    path = ledgers / f"{name}.json"
    frozen = series.frozen(name) if series.path_of(name).is_file() else series.now(name)
    if not path.is_file():
        return {"series": name, "attempts": [], "decisions": {one: decision(one, frozen, []) for one in frozen["comparisons"]}}
    found, doubt = load_json(path), ""
    if not series.path_of(name).is_file() or series.digest(frozen) != found["frozen sha256"]:
        doubt = "it was judged for another frozen record"
    elif not series.of_this_tool(frozen):
        doubt = "it is an attempt of another version of the tool"
    elif other := series.problems(name):
        doubt = f"the series was frozen for something else than what is here: {', '.join(other)}"
    elif found["policy sha256"] != judge.policy():
        doubt = "it was judged by other rules than today's"
    rows, answers, about = [], {}, ("attempt", "comparison", "budget", *SAID, "pack")
    for row in found["attempts"]:
        if doubt:
            answer = {"state": UNCHECKED, "reason": doubt}
        elif (data := _packed(row, packs)) is not None and sha256(data) != row["pack"]["sha256"]:
            answer = {"state": INVALID, "reason": "its packed file is not the one that was judged"}
        else:
            answer = {key: value for key, value in row.items() if key not in about}
        rows.append({**{key: row[key] for key in about if key in row}, **answer})
        answers.setdefault(judge.name_of(pathlib.Path(row["attempt"])), []).append((row["attempt"], row["budget"], answer))
    decisions = {one: decision(one, frozen, answers.get(one, [])) for one in frozen["comparisons"]}
    return {"series": name, "attempts": rows, "decisions": decisions}


# ---------------------------------------------------------- the command line


def _named(options: argparse.Namespace) -> list[str]:
    if options.public:
        return [*contracts.SEED["examples"], *contracts.SEED["public"]]
    if options.paper:
        return contracts.names()
    return [known(name, options.variant) for name in options.names]


def _say(line: str) -> None:
    print(line, flush=True)


def _show(frozen: Mapping, names: Iterable[str], fresh: bool = False) -> dict[str, dict]:
    """Print every attempt with the reason why it does not count, if it does not."""
    found = {}
    for name in names:
        rows = [(p.name, _budget(p), judged(p, frozen, WORK, fresh)) for p in attempts(name, frozen["series"])]
        found[name] = decision(name, frozen, rows)
        for attempt, _, answer in rows:
            why = found[name]["excluded"].get(attempt)
            _say(f"{attempt:48} {'counts: ' + answer['verdict'] if not why else 'does not count. ' + why}")
        if found[name]["counts"] is None and rows:
            _say(f"  {name} is open: {found[name]['why']}")
    return found


def again(name: str, ledgers: pathlib.Path = LEDGERS, packs: Sequence[pathlib.Path] = PACKS) -> list[str]:
    """Judge every attempt of a ledger afresh, from its packed file and in an empty folder. The answer says what is not as it was."""
    if not (path := ledgers / f"{name}.json").is_file():
        raise series.SeriesError(f"the series {name} has no ledger. `candidate.py collect` writes one")
    if problems := fetch(name, ledgers, packs):
        return problems
    found = load_json(path)
    with tempfile.TemporaryDirectory() as scratch:
        work = pathlib.Path(scratch)
        return unpack(found, work, packs) or [f"not as in the ledger: {path}" for path in compared(found, ledger(series.frozen(name), work))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("run", "recheck", "show", "collect", "check"))
    parser.add_argument("names", nargs="*", metavar="CASE")
    parser.add_argument("--variant", help="replace a program, or compare more, as contracts.toml says")
    parser.add_argument("--public", action="store_true", help="the twenty comparisons that anybody can try")
    parser.add_argument("--paper", action="store_true", help="all 59 comparisons")
    parser.add_argument("--series", default=PLAN["series"], help="a frozen series, or 'trial'")
    parser.add_argument("--pending", action="store_true", help="leave out the cases that this series has already settled")
    parser.add_argument("--packs", type=pathlib.Path, default=PACKS[-1], help="where collect puts the packed attempts")
    options = parser.parse_args()
    if options.variant and len(options.names) != 1:
        parser.error("--variant goes with one case")
    if options.action not in ("show", "collect", "check") and options.public + options.paper + bool(options.names) != 1:
        parser.error("name some cases, or say --public or --paper")
    try:
        names = _named(options)
        if options.action == "check":
            problems = again(options.series)
            for problem in problems:
                _say(f"candidate: {problem}")
            _say(f"candidate: every attempt of the series {options.series} was judged afresh, {len(problems)} problems")
            return 1 if problems else 0
        frozen = chosen(options.series)
    except (contracts.ContractError, series.SeriesError) as problem:
        print(f"candidate: {problem}", file=sys.stderr)
        return 3
    if frozen["series"] != options.series:
        _say(f"candidate: the series {options.series} is not frozen for this version of the tool, so this belongs to the series {TRIAL} and does not count")
    if options.action == "collect":
        found = collect(frozen, packs=options.packs)
        settled = [name for name, row in found["decisions"].items() if row["counts"]]
        _say(f"candidate: {len(found['attempts'])} attempts, {len(settled)} of {len(found['decisions'])} comparisons settled")
        return 0
    if options.action == "show":
        _show(frozen, names or sorted({judge.name_of(p) for p in attempts(of=frozen["series"])}))
        return 0
    if options.action == "recheck":
        found = _show(frozen, names, fresh=True)
        missing = [name for name in names if not attempts(name, frozen["series"])]
        for name in missing:
            _say(f"candidate: {name} has no attempt in the series {frozen['series']}")
        return 0 if all(row["counts"] for row in found.values()) else 1
    if options.pending:
        names = [name for name, row in decided(names, frozen).items() if not row["counts"]]
    for name in names:
        run(name, frozen, say=_say)
    found = decided(names, frozen)
    good = [name for name in names if found[name]["counts"]]
    if len(names) != 1:
        _say(f"candidate: {len(good)} of {len(names)} as expected")
    for name in names:
        if name not in good:
            _say(f"candidate: {name} is open: {found[name]['why']}")
    return 0 if len(good) == len(names) else 1


if __name__ == "__main__":
    sys.exit(main())
