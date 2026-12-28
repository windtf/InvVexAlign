#!/usr/bin/env python3
"""Run InvVexAlign on the comparisons, and keep everything that a run leaves behind.

    python3 parity/candidate.py run CASE...                 these comparisons, one after another
    python3 parity/candidate.py run CASE --variant NAME     the same comparison with one program replaced
    python3 parity/candidate.py run --public | --paper      the twenty public comparisons, or all 59
    python3 parity/candidate.py recheck CASE...             check the newest result of each case again
    python3 parity/candidate.py show                        judge every attempt again, and change nothing

An attempt is what a user would do, in fresh processes: ``aligncheck verify`` with the case
file, a check of the evidence without any package, a check that reads the programs again, and
for a difference a replay of its input. The tool keeps nothing from one process to the next, so
every attempt starts cold. Nothing tells it which answer is expected, and a case file has no
place for a hint.

Each attempt gets a folder of its own under .tools/parity/candidate, named after its time, case
and series, and is never overwritten. What it shows is worked out from the files in there, not
from what the run says about itself. plan.toml has the budgets, and says when a case gets a
second attempt.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import hashlib
import json
import os
import pathlib
import platform
import shlex
import signal
import subprocess
import sys
import threading
import tomllib
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

import contracts

from cases import CASES

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCES = ROOT / "src"
WORK = ROOT / ".tools" / "parity" / "candidate"
PLAN = tomllib.loads((HERE / "plan.toml").read_text())

EQUIVALENT, DIFFERENT, UNKNOWN = "EQUIVALENT", "DIFFERENT", "UNKNOWN"
#: The exit status that goes with each verdict.
STATUS = {EQUIVALENT: 0, DIFFERENT: 1, UNKNOWN: 2}
ERROR_STATUS = 3
FINISHED = "finished"

#: Runs the command line tool from its sources alone. ``-I -S`` leaves Python without any installed package.
ALONE = "import sys; sys.path.insert(0, sys.argv.pop(1)); from invexalign.cli import main; raise SystemExit(main())"


@dataclass(frozen=True)
class Budget:
    """What one attempt may use."""

    profile: str
    #: Solver processes at a time, and seconds for each question of a proof.
    jobs: int
    query_seconds: int
    #: Seconds for the whole verification, after which it is stopped.
    seconds: int


def budgets() -> list[Budget]:
    """The budgets in the order in which a case gets them."""
    return [Budget(name, **PLAN["profiles"][name]) for name in PLAN["order"]]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_digest() -> str:
    """Identifies the verifier: every file of the package, whatever else is in the repository."""
    files = sorted(p for p in (SOURCES / "invexalign").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return sha256("".join(f"{sha256(p.read_bytes())}  {p.relative_to(SOURCES).as_posix()}\n" for p in files).encode())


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


def measured(command: Sequence[str], log: pathlib.Path, environment: Mapping[str, str], seconds: float) -> dict:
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
        process = subprocess.Popen(command, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=dict(environment), start_new_session=True)
        clock = threading.Timer(seconds, stop)
        clock.start()
        _, status, used = os.wait4(process.pid, 0)
        clock.cancel()
    process.returncode = os.waitstatus_to_exitcode(status)
    ended = datetime.datetime.now(datetime.UTC)
    return {
        "command": list(command),
        "started": began.isoformat(timespec="seconds"),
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


def attempt(name: str, budget: Budget, series: str, work: pathlib.Path = WORK, say: Callable[[str], None] = print) -> pathlib.Path:
    """One comparison from the case file to checked evidence, in a new folder."""
    from invexalign.solver import find_bitwuzla

    began = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    folder = work / "attempts" / f"{began}-{name}-{series}"
    folder.mkdir(parents=True)
    contract = contracts.contract(name)
    solver = pathlib.Path(find_bitwuzla().path).resolve()
    revision = _said("git", "rev-parse", "HEAD")
    record = {
        "schema": 1,
        "attempt": folder.name,
        "series": series,
        "case": contracts.parent(name),
        "variant": name.removeprefix(f"{contracts.parent(name)}-") if name in contracts.variants() else None,
        "profile": contract.profile,
        "assistance": "automatic",
        "contract": {"version": contract.version, "sha256": contract.digest},
        "case file": {"path": f"parity/cases/{name}.toml", "sha256": sha256((CASES / f"{name}.toml").read_bytes())},
        "candidate": {
            "revision": revision,
            "changed since": bool(_said("git", "status", "--porcelain", "--", "src", "parity")),
            "source sha256": source_digest(),
        },
        "solver": {"program": solver.name, "sha256": sha256(solver.read_bytes())},
        "budget": dataclasses.asdict(budget),
        "machine": _machine(),
        "steps": {},
    }
    bundle = folder / "bundle"
    tool = [sys.executable, "-m", "invexalign.cli"]
    alone = [sys.executable, "-I", "-S", "-c", ALONE, str(SOURCES)]
    jobs = ["--jobs", str(budget.jobs)]
    plain = {"PATH": "/usr/local/bin:/usr/bin:/bin", "INVEXALIGN_BITWUZLA": str(solver)}
    full = {**os.environ, "INVEXALIGN_BITWUZLA": str(solver), "PYTHONPATH": str(SOURCES)}
    verify = [*tool, "verify", str(CASES / f"{name}.toml"), "--out", str(bundle), "--timeout", str(budget.query_seconds), *jobs]
    say(f"{folder.name}\n  $ {_shown(verify)}")

    def step(title: str, command: list[str], environment: Mapping[str, str], seconds: float) -> dict:
        found = measured(command, folder / f"{title}.log", environment, seconds)
        found["bundle afterwards"] = _identity(bundle)
        record["steps"][title] = found
        last = (folder / f"{title}.log").read_text(errors="replace").strip().splitlines()
        verdict = next(
            (line for line in last if line.startswith((EQUIVALENT, DIFFERENT, UNKNOWN, "ACCEPTED", "REJECTED", "reproduced"))), last[-1] if last else ""
        )
        say(f"  {title}: exit status {found['exit status']} after {found['wall seconds']} s. {verdict[:150]}")
        return found

    step("verify", verify, full, budget.seconds)
    if (bundle / "manifest.json").is_file():
        step("recheck without packages", [*alone, "recheck", str(bundle), *jobs], plain, budget.seconds)
        step("recheck from the programs", [*tool, "recheck", str(bundle), "--regenerate", *jobs], full, budget.seconds)
    if (saved := bundle / "counterexample.json").is_file():
        step("replay", [*tool, "replay", str(saved)], full, budget.seconds)
    (folder / "record.json").write_text(json.dumps(record, indent=1) + "\n")
    _seal(folder)
    say(f"  evidence: {folder.relative_to(ROOT) if folder.is_relative_to(ROOT) else folder}")
    return folder


def _identity(bundle: pathlib.Path) -> str | None:
    """The manifest has a digest for every other file."""
    path = bundle / "manifest.json"
    return sha256(path.read_bytes()) if path.is_file() else None


SEAL = "complete"


def _seal(folder: pathlib.Path) -> None:
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    (folder / SEAL).write_text("".join(f"{sha256(p.read_bytes())}  {p.relative_to(folder).as_posix()}\n" for p in files))


# ------------------------------------------------------------------- judging


class Contradiction(ValueError):
    """The files of an attempt are incomplete, altered, or do not fit together."""


def _need(condition: object, problem: str) -> None:
    if not condition:
        raise Contradiction(problem)


def judge(folder: pathlib.Path) -> dict:
    """What an attempt shows. Files that are missing, altered or at odds give ``invalid_evidence``."""
    try:
        return _judge(folder)
    except (Contradiction, OSError, ValueError, KeyError, TypeError) as problem:
        what = f"there is no {problem}" if isinstance(problem, KeyError) else str(problem)
        return {"state": "invalid_evidence", "reason": what}


def _judge(folder: pathlib.Path) -> dict:
    listed = dict(reversed(line.split("  ", 1)) for line in (folder / SEAL).read_text().splitlines())
    there = {p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file() and p.name != SEAL}
    _need(listed.keys() == there.keys(), "the seal does not list exactly the files that are there")
    for path, digest in listed.items():
        _need(sha256(there[path].read_bytes()) == digest, f"{path} was changed after the attempt")
    record = json.loads((folder / "record.json").read_text())
    name = known(record["case"], record["variant"])
    steps = record["steps"]
    first = steps["verify"]
    _need(first["command"][:4] == [first["command"][0], "-m", "invexalign.cli", "verify"], "the attempt did not start with the command line tool")
    if first["stopped at the limit"]:
        return {"state": "timed_out", "reason": f"stopped after {first['limit seconds']} seconds"}
    log = (folder / "verify.log").read_text(errors="replace")
    if first["exit status"] not in STATUS.values():
        last = log.strip().splitlines()[-1:] or ["no output"]
        state = "crashed"
        if first["exit status"] == -signal.SIGKILL or "MemoryError" in log:
            state = "out_of_memory"
        elif first["exit status"] == ERROR_STATUS and "Traceback" not in log:  # the case or the installation is at fault
            state = "blocked_before_start"
        return {"state": state, "reason": f"exit status {first['exit status']}: {last[0]}"}

    bundle = folder / "bundle"
    result = json.loads((bundle / "result.json").read_text())
    verdict = result["verdict"]
    _need(STATUS.get(verdict) == first["exit status"], f"the verdict {verdict} does not go with exit status {first['exit status']}")
    _need(any(line.startswith(f"{verdict}: ") for line in log.splitlines()), "the log does not show the verdict of the evidence")
    wanted = tomllib.loads((CASES / f"{name}.toml").read_text())
    _need(json.loads((bundle / "case.json").read_text()) == wanted, "the evidence is about another case")
    for side in ("left", "right"):
        _need(sha256((bundle / "functions" / f"{side}.bin").read_bytes()) == wanted[side]["sha256"], f"the evidence has another {side} program")
    _need(result["contract profile"] == record["profile"], "the evidence is about another contract profile")
    _need({step["bundle afterwards"] for step in steps.values()} == {_identity(bundle)}, "a check changed the evidence")
    found = {
        "state": FINISHED,
        "verdict": verdict,
        "reason": result["reason"],
        "claims": {claim["claim"]: claim["status"] for claim in result["claims"]},
        "obligations": sum(result["counters"]["obligations"].values()),
        "problems": [],
    }
    found["problems"] = list(_doubts(folder, verdict, steps, found["obligations"]))
    return found


def _doubts(folder: pathlib.Path, verdict: str, steps: Mapping[str, Mapping], obligations: int) -> Iterable[str]:
    """Why the evidence does not carry the verdict, going by the checks that followed."""

    def output(title: str) -> str:
        return (folder / f"{title}.log").read_text(errors="replace")

    if verdict == UNKNOWN:
        return
    alone, programs = "recheck without packages", "recheck from the programs"
    for title in (alone, programs):
        if title not in steps:
            yield f"there was no {title}"
        elif f"ACCEPTED: {verdict}, {obligations} of {obligations} saved queries" not in output(title):
            yield f"the {title} did not accept every query"
    if verdict == EQUIVALENT:
        yield from (
            f"the {title} has exit status {steps[title]['exit status']}" for title in (alone, programs) if title in steps and steps[title]["exit status"]
        )
    else:
        # Without an engine for the machine code a difference has to stay open.
        if alone in steps and steps[alone]["exit status"] != STATUS[UNKNOWN]:
            yield f"the {alone} claims to have confirmed a difference"
        if programs in steps and (steps[programs]["exit status"] or "confirmed on both sides" not in output(programs)):
            yield f"the {programs} did not confirm the difference"
        if "replay" not in steps or steps["replay"]["exit status"] or "\nreproduced: " not in output("replay"):
            yield "the replay did not reproduce the difference"
    if programs in steps and "lifted again and gave the same semantics" not in output(programs):
        yield "the programs were not lifted again"


def attempts(work: pathlib.Path = WORK) -> list[pathlib.Path]:
    folder = work / "attempts"
    return sorted(p for p in folder.iterdir() if (p / SEAL).is_file()) if folder.is_dir() else []


def _name(folder: pathlib.Path) -> str:
    return folder.name.partition("-")[2].rpartition("-")[0]


# ------------------------------------------------------------------ the plan


def finished(judged: Mapping) -> bool:
    """Whether the plan has nothing more to try after such an attempt."""
    return judged["state"] == FINISHED and judged["verdict"] not in PLAN["retry"]["verdicts"]


def run(name: str, series: str, work: pathlib.Path = WORK, say: Callable[[str], None] = print) -> dict:
    """Attempts with one budget after the other, until one settles the case."""
    judged: dict = {}
    for budget in budgets():
        judged = judge(attempt(name, budget, series, work, say))
        for problem in [*judged.get("problems", []), *([judged["reason"]] if judged["state"] != FINISHED else [])]:
            say(f"  {judged['state']}: {problem}")
        if finished(judged):
            break
        if judged["state"] != FINISHED and judged["state"] not in PLAN["retry"]["states"]:
            break
    return judged


def satisfied(name: str, judged: Mapping) -> bool:
    """Whether an attempt gave the answer that the case should have, with evidence that holds."""
    return judged["state"] == FINISHED and judged["verdict"] == contracts.expected(name) and not judged["problems"]


def recheck(folder: pathlib.Path, say: Callable[[str], None] = print) -> bool:
    """Both checks once more, today and with today's checker. The files of the attempt stay as they are."""
    from invexalign.cli import main as tool

    judged = judge(folder)
    say(f"{folder.name}: {judged['state']}{', ' + judged['verdict'] if 'verdict' in judged else ''}")
    if judged["state"] != FINISHED:
        say(f"  {judged['reason']}")
        return False
    good = tool(["recheck", str(folder / "bundle"), "--regenerate"]) == 0
    return good and judge(folder) == judged


def _chosen(options: argparse.Namespace) -> list[str]:
    if options.public:
        return [*contracts.SEED["examples"], *contracts.SEED["public"]]
    if options.paper:
        return contracts.names()
    return [known(name, options.variant) for name in options.names]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("run", "recheck", "show"))
    parser.add_argument("names", nargs="*", metavar="CASE")
    parser.add_argument("--variant", help="replace a program, or compare more, as contracts.toml says")
    parser.add_argument("--public", action="store_true", help="the twenty comparisons that anybody can try")
    parser.add_argument("--paper", action="store_true", help="all 59 comparisons")
    parser.add_argument("--series", default=PLAN["series"])
    parser.add_argument("--pending", action="store_true", help="leave out the cases that this series has already settled with today's code")
    options = parser.parse_args()
    if options.action == "show":
        for folder in attempts():
            judged = judge(folder)
            print(f"{folder.name:48} {judged['state']:18} {judged.get('verdict', '')} {'; '.join(judged.get('problems', [])) or judged.get('reason', '')}")
        return 0
    if options.variant and len(options.names) != 1:
        parser.error("--variant goes with one case")
    if options.public + options.paper + bool(options.names) != 1:
        parser.error("name some cases, or say --public or --paper")
    try:
        names = _chosen(options)
    except contracts.ContractError as problem:
        print(f"candidate: {problem}", file=sys.stderr)
        return 3
    if options.action == "recheck":
        newest = {_name(folder): folder for folder in attempts() if folder.name.endswith(f"-{options.series}")}
        missing = [name for name in names if name not in newest]
        for name in missing:
            print(f"candidate: {name} has no attempt in the series {options.series}")
        return 0 if all([recheck(newest[name]) for name in names if name in newest]) and not missing else 1
    if options.pending:
        names = [name for name in names if name not in settled(options.series)]
    good = {name: satisfied(name, run(name, options.series, say=lambda line: print(line, flush=True))) for name in names}
    if len(names) != 1:
        print(f"candidate: {sum(good.values())} of {len(good)} as expected" + "".join(f"\ncandidate: {name} is open" for name in good if not good[name]))
    return 0 if all(good.values()) else 1


def settled(series: str, work: pathlib.Path = WORK) -> dict[str, pathlib.Path]:
    """The attempts of a series, by case, that give the right answer and come from today's code."""
    today = source_digest()
    found: dict[str, pathlib.Path] = {}
    for folder in attempts(work):
        name = _name(folder)
        if name in found or not folder.name.endswith(f"-{series}"):
            continue
        record = json.loads((folder / "record.json").read_text())
        if record["candidate"]["source sha256"] == today and satisfied(name, judge(folder)):
            found[name] = folder
    return found


if __name__ == "__main__":
    sys.exit(main())
