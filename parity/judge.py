"""What an attempt shows, worked out from its files and from a fresh check.

An attempt is a folder that anybody could have written. So nothing in it is taken for granted:

* Its record has to agree, part by part, with the record that was frozen before the series began
  (series.py): the comparison, the contract, the programs, the source of the tool, the solver, the
  budget and the whole command.
* The evidence is checked again here, in two new processes. One has no installed package, and the
  other lifts the programs again and runs the input of a difference on both. Both hold it against the
  case file of this checkout. What they find counts. The log of the attempt does not.
* A proof can be right and still say less than the authors do. So the solver is asked here whether the
  authors' claim follows from it, for the functions and the contract in the evidence (transfer.py).
  transfer.json has the same answer about the case file. It can keep a run from counting, but no run
  counts because of it.
* Nothing in the evidence can show that the tool has no answer. So where UNKNOWN is the right one, the
  tool has to give it here once more, and for the reason that the frozen record has.

The answer has a state. ``finished`` means that there is a verdict, and that both checks bear it out.
``invalid_evidence`` means that something is missing, altered or at odds. ``unchecked`` means that a check
could not run or did not end, which says nothing about the attempt. The other states tell how a run
ended without a verdict.

Every check that ran is kept with its logs, but it is only used again by the process that made it, for
the same files and the same rules. Such a process remembers the digest of what it wrote. Whatever else
lies in that folder, or comes with an attempt, could have been written by anybody, whatever its own
checksums say. So a later process checks the evidence again.
"""

from __future__ import annotations

import dataclasses
import datetime
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import tomllib
from collections.abc import Callable, Iterator, Mapping

import contracts
import series
from series import ROOT, SOURCES, sha256

from invexalign import bundle
from invexalign.bundle import SCHEMA, load_json
from invexalign.outcome import GROWTH
from invexalign.solver import SAT, UNSAT, Budget, SolverMissing, find_bitwuzla

HERE = pathlib.Path(__file__).resolve().parent
#: For each comparison, what the solver once said about its case file: whether a proof for it is a proof of the authors' claim.
TRANSFER = HERE / "transfer.json"
#: The place in an answer that says whether the authors' claim follows from a proof, and what stands there if it does.
CLAIM, FOLLOWS = "authors' claim", "follows"
#: The place in an answer that says whether the tool still has none where it should have none, and what stands there if that is so.
AGAIN, SAME = "asked again", "the same answer"
SEAL, RUNNER = "complete", "runner.json"

EQUIVALENT, DIFFERENT, UNKNOWN = "EQUIVALENT", "DIFFERENT", "UNKNOWN"
#: The exit status that goes with each verdict.
STATUS = {EQUIVALENT: 0, DIFFERENT: 1, UNKNOWN: 2}
ERROR_STATUS = 3
FINISHED, INVALID, UNCHECKED = "finished", "invalid_evidence", "unchecked"
RUNNING, TIMED_OUT, OUT_OF_MEMORY, CRASHED, BLOCKED = "running", "timed_out", "out_of_memory", "crashed", "blocked_before_start"

#: Runs the command line tool from its sources alone. ``-I -S`` leaves Python without any installed package.
ALONE = "import sys; sys.path.insert(0, sys.argv.pop(1)); from invexalign.cli import main; raise SystemExit(main())"
#: The two checks, by the name of their report.
CHECKS = ("without packages", "from the programs")
#: Seconds that starting and stopping a process may take on top of its limit.
GRACE = 60
#: The seals of the checks that this process has made. They are nowhere but in its memory, so no file can add one.
_MADE_HERE: set[str] = set()


class Contradiction(ValueError):
    """The files of an attempt are incomplete, altered, or do not fit together."""


class Unfinished(RuntimeError):
    """A check did not run to its end, so it says nothing."""


def need(condition: object, problem: str) -> None:
    if not condition:
        raise Contradiction(problem)


# --------------------------------------------------------------------- files


def write_seal(folder: pathlib.Path) -> None:
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p != folder / SEAL)
    (folder / SEAL).write_text("".join(f"{sha256(p.read_bytes())}  {p.relative_to(folder).as_posix()}\n" for p in files))


def sealed(folder: pathlib.Path) -> str:
    """The digest of a seal that fits: it stands for every byte of the folder."""
    text = (folder / SEAL).read_text()
    listed = dict(reversed(line.split("  ", 1)) for line in text.splitlines())
    there = {p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file() and p != folder / SEAL}
    need(listed.keys() == there.keys(), "the seal does not list exactly the files that are there")
    for path, digest in listed.items():
        need(sha256(there[path].read_bytes()) == digest, f"{path} was changed after the attempt")
    return sha256(text.encode())


def _boot() -> str:
    return pathlib.Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def begin(folder: pathlib.Path) -> None:
    """Leave a note of who works on an attempt, until it is sealed."""
    (folder / RUNNER).write_text(json.dumps({"process": os.getpid(), "boot": _boot()}))


def finish(folder: pathlib.Path) -> None:
    (folder / RUNNER).unlink()
    write_seal(folder)


def busy(folder: pathlib.Path) -> bool:
    """Whether somebody still works on an attempt."""
    return not (folder / SEAL).is_file() and unsealed(folder)["state"] == RUNNING


def unsealed(folder: pathlib.Path) -> dict:
    """What can be said about an attempt without a seal: somebody still works on it, or something cut it off."""
    try:
        runner = load_json(folder / RUNNER)
        if runner["boot"] == _boot() and b"candidate" in pathlib.Path(f"/proc/{runner['process']}/cmdline").read_bytes():
            return {"state": RUNNING, "reason": f"process {runner['process']} works on it"}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"state": CRASHED, "reason": "something cut the attempt off, and it has no complete record"}


#: Whatever decides which attempts there are, what each one shows, and which one counts. The last four are about the authors' claims.
RULES = ("judge.py", "series.py", "history.py", "candidate.py", "transfer.py", "contracts.py", "contracts.toml", "transfer.json")


def policy() -> str:
    """Identifies the rules by which an attempt is judged: the files that decide it, the authors' claims, and the checker.

    If one of these files is missing, the answer says so. No record of a check with all of them fits it then.
    """
    files = [HERE / name for name in RULES]
    return sha256("".join([series.source_digest(), *(sha256(p.read_bytes()) if p.exists() else f"{p.name} is missing" for p in files)]).encode())


# ----------------------------------------------------------------- the record

#: Every field of a record, with its type. There are no others, and none may be missing.
RECORD = {
    "schema": int, "attempt": str, "series": str, "frozen sha256": str, "folder": str, "budget": str,
    "comparison": dict, "tool": dict, "solver": dict, "revision": dict, "machine": dict, "run": dict,
}  # fmt: skip
RUN = {
    "command": list, "process": list, "started": str, "wall seconds": float, "processor seconds": float,
    "peak memory of the largest process kB": int, "limit seconds": int, "stopped at the limit": bool, "exit status": int, "manifest sha256": (str, type(None)),
}  # fmt: skip
REVISION = {"commit": str, "changed since": bool}


def shaped(data: object, shape: Mapping, what: str) -> None:
    """A table with exactly these entries, each of its type."""
    need(isinstance(data, dict), f"{what} is not a table")
    assert isinstance(data, dict)
    for key in sorted(shape.keys() - data.keys()):
        need(False, f"{what} does not say: {key}")
    for key in sorted(data.keys() - shape.keys()):
        need(False, f"{what} has something that does not belong there: {key}")
    for key, kind in shape.items():
        fits = isinstance(data[key], kind) and (kind is bool or not isinstance(data[key], bool))
        need(fits, f"{what} has the wrong kind of value for {key}")


def command(frozen: Mapping, name: str, budget: Mapping, python: str, attempt: str) -> list[str]:
    """What an attempt has to run, word by word."""
    words = {"python": python, "attempt": attempt, "case": series.entries(frozen)[name]["case file"]["path"], **budget}
    return [word.format_map(words) for word in frozen["commands"]["verify"]]


def name_of(folder: pathlib.Path) -> str:
    """The comparison that the name of an attempt's folder speaks of."""
    return folder.name.partition("-")[2].rpartition("-")[0]


def recorded(folder: pathlib.Path, frozen: Mapping) -> dict:
    """The record of an attempt, after each part was compared with what was frozen."""
    record = load_json(folder / "record.json")
    shaped(record, RECORD, "the record")
    need(record["schema"] == 2, f"the record has schema {record['schema']}, and this program reads 2")
    need(record["attempt"] == folder.name, "the record belongs to an attempt of another name")
    need(record["series"] == frozen["series"], f"the attempt belongs to the series {record['series']}")
    need(record["frozen sha256"] == series.digest(frozen), "the attempt was made for another frozen record")
    name, entries = name_of(folder), series.entries(frozen)
    need(name in entries, f"there is no comparison {name!r}")
    need(record["attempt"].endswith(f"-{name}-{record['series']}"), "the name of the attempt does not fit its comparison and series")
    for part, wanted in (("comparison", entries[name]), ("tool", frozen["tool"]), ("solver", frozen["solver"])):
        if other := series.differences(record[part], wanted):
            need(False, f"the {part} is not the one that was frozen: {', '.join(other)}")
    shaped(record["revision"], REVISION, "the revision")
    if record["series"] != series.TRIAL:
        clean = re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", record["revision"]["commit"]) and not record["revision"]["changed since"]
        need(clean, "the attempt did not start from a clean checkout of one commit")
    need(record["budget"] in frozen["plan"]["order"], f"there is no budget {record['budget']!r}")
    budget, run = frozen["plan"]["budgets"][record["budget"]], record["run"]
    shaped(run, RUN, "the run")
    python = str(record["machine"].get("python program"))
    need(pathlib.PurePath(record["folder"]).name == folder.name, "the attempt ran in a folder of another name")
    need(run["command"] == command(frozen, name, budget, python, record["folder"]), "the command is not the one that was frozen")
    need(run["process"] == run["command"], "the process that ran is not the command")
    need(run["limit seconds"] == budget["seconds"], "the run had another time limit than its budget")
    began = datetime.datetime.fromisoformat(run["started"])
    named = datetime.datetime.strptime(folder.name.partition("-")[0], "%Y%m%dT%H%M%SZ").replace(tzinfo=datetime.UTC)
    need(0 <= (began - named).total_seconds() <= GRACE, "the run did not start when the name of the attempt says")
    need(0 <= run["wall seconds"] <= budget["seconds"] + GRACE, "the run took longer than its limit allows")
    if run["stopped at the limit"]:
        need(run["exit status"] == -signal.SIGKILL and run["wall seconds"] >= budget["seconds"], "the run was not stopped at its limit")
    return record


def case_file(entry: Mapping) -> pathlib.Path:
    """The case file of a comparison in this checkout, if it is the one that was frozen."""
    path = ROOT / entry["case file"]["path"]
    if not path.is_file() or sha256(path.read_bytes()) != entry["case file"]["sha256"]:
        raise Unfinished(f"{entry['case file']['path']} here is not the one that was frozen")
    return path


def evidence_of(folder: pathlib.Path, record: Mapping, frozen: Mapping) -> dict:
    """What the evidence says about itself, as far as it fits the run. Whether it is true is for the checks to say."""
    bundle, run, budget = folder / "bundle", record["run"], frozen["plan"]["budgets"][record["budget"]]
    manifest = bundle / "manifest.json"
    need(manifest.is_file(), "the evidence has no manifest")
    need(sha256(manifest.read_bytes()) == run["manifest sha256"], "the evidence is not the one that the run left behind")
    case = tomllib.loads(case_file(series.entries(frozen)[name_of(folder)]).read_text())
    if other := series.differences(load_json(bundle / "case.json"), case):
        need(False, f"the evidence is about another case, or about one with other settings: {', '.join(other)}")
    result, index = load_json(bundle / "result.json"), load_json(bundle / "obligations" / "index.json")
    if series.of_this_tool(frozen):  # An older format may leave out what this version always says, such as an input in doubt.
        need(result["schema"] == SCHEMA, f"the evidence has format {result['schema']}, and this version of the tool writes {SCHEMA}")
    verdict = result["verdict"]
    need(STATUS.get(verdict) == run["exit status"], f"the verdict {verdict} does not go with exit status {run['exit status']}")
    log = (folder / "verify.log").read_text(errors="replace")
    need(f"{verdict}: {result['reason']}" in log.splitlines(), "the log does not show the verdict of the evidence")
    solver, packages = frozen["solver"], frozen["tool"]["packages"]
    said = {"name": solver["name"], "version": solver["version"], "options": []}
    need((index["solver"], index["second solver"]) == (said, None), "the evidence names another solver, or other options for it")
    if "steps" in budget:  # Before the series m5b a search had one step, and neither the plan nor the evidence speaks of it.
        need(result["search"]["at most"] == {"steps": budget["steps"]}, "the search had other limits than the budget")
    allowed = [Budget(1000 * budget["query_seconds"], budget["memory_mb"]).grown(GROWTH**step) for step in range(budget.get("steps", 1))]
    need(index["budget"] in map(dataclasses.asdict, allowed), "the questions had other limits than any step of the search may have")
    used = {name: result["versions"].get(name) for name in (*packages, solver["name"])}
    need(used == {**packages, solver["name"]: solver["version"]}, "the evidence was made with other versions of the packages or of the solver")
    return {"verdict": verdict, "reason": result["reason"], "manifest sha256": run["manifest sha256"]}


def ending(folder: pathlib.Path, run: Mapping) -> dict | None:
    """How a run ended that gave no verdict."""
    if run["stopped at the limit"]:
        return {"state": TIMED_OUT, "reason": f"stopped after {run['limit seconds']} seconds"}
    if run["exit status"] in STATUS.values():
        return None
    log = (folder / "verify.log").read_text(errors="replace")
    last = log.strip().splitlines()[-1:] or ["no output"]
    state = CRASHED
    if run["exit status"] == -signal.SIGKILL or "MemoryError" in log:
        state = OUT_OF_MEMORY
    elif run["exit status"] == ERROR_STATUS and "Traceback" not in log:  # the case or the installation is at fault
        state = BLOCKED
    return {"state": state, "reason": f"exit status {run['exit status']}: {last[0]}"}


# ----------------------------------------------------------------- the checks


def _environment(solver: str, packages: bool) -> dict[str, str]:
    plain = {"PATH": "/usr/local/bin:/usr/bin:/bin", "INVEXALIGN_BITWUZLA": solver}
    kept = {key: os.environ[key] for key in ("HOME", "LANG", "TMPDIR", "QEMU_AARCH64") if key in os.environ}
    return {**plain, **kept, "PYTHONPATH": str(SOURCES)} if packages else plain


def _new_process(words: list[str], log: pathlib.Path, environment: Mapping[str, str], seconds: float) -> int:
    """How a new process ends. When its time is over, it is stopped with all that it has started."""
    with log.open("wb") as out:
        started = subprocess.Popen(words, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=ROOT, env=environment, start_new_session=True)
        clock = threading.Timer(seconds, lambda: os.killpg(started.pid, signal.SIGKILL))
        clock.start()
        status = started.wait()
        clock.cancel()
    return status


def _last(log: pathlib.Path) -> str:
    return (log.read_text(errors="replace").strip().splitlines()[-1:] or ["no output"])[0]


def ask(bundle: pathlib.Path, case: pathlib.Path, out: pathlib.Path, solver: str, jobs: int, seconds: float, native: bool = False) -> dict:
    """Both checks of some evidence, one after the other in new processes, and what each of them reported.

    With ``native``, a difference is also replayed on this processor. The run had to do so, too, or its evidence would not say it.
    """
    commands = {
        CHECKS[0]: [sys.executable, "-I", "-S", "-c", ALONE, str(SOURCES), "recheck", str(bundle), "--case", str(case), "--jobs", str(jobs)],
        CHECKS[1]: [sys.executable, "-m", "invexalign.cli", "recheck", str(bundle), "--regenerate", "--case", str(case), "--jobs", str(jobs)],
    }
    commands[CHECKS[1]] += ["--native"] if native else []
    found = {}
    for name, words in commands.items():
        report, log = out / f"{name}.json", out / f"{name}.log"
        status = _new_process([*words, "--report", str(report)], log, _environment(solver, packages=name == CHECKS[1]), seconds)
        if not report.is_file():
            raise Unfinished(f"the check {name} ended with status {status} and without a report: {_last(log)}")
        found[name] = {"exit status": status, **load_json(report)}
    return found


def repeated(name: str, budget: Mapping, frozen: Mapping, out: pathlib.Path, solver: str) -> dict:
    """What the tool says today about a comparison, when it runs once more with the command on record.

    A proof and a difference have evidence that somebody else can check. That the tool found nothing is only a sentence in
    a file, and anybody can write one.
    """
    log, evidence = out / f"{AGAIN}.log", out / "bundle"
    status = _new_process(command(frozen, name, budget, sys.executable, str(out)), log, _environment(solver, packages=True), budget["seconds"])
    if status not in STATUS.values():
        raise Unfinished(f"the tool ran once more, ended with status {status} and gave no answer: {_last(log)}")
    said = load_json(evidence / "result.json")
    shutil.rmtree(evidence)
    return {"exit status": status, "verdict": said["verdict"], "reason": said["reason"]}


def _stamp() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%S%fZ")


def _earlier(place: pathlib.Path, identity: Mapping) -> pathlib.Path | None:
    """The newest check that this process has made of exactly these files under exactly these rules, if its own files are as it left them."""
    for folder in sorted(place.glob("*"), reverse=True):
        try:
            if sealed(folder) in _MADE_HERE and load_json(folder / "check.json")["identity"] == identity:
                return folder
        except (Contradiction, OSError, ValueError, KeyError, TypeError):
            continue
    return None


def checked(folder: pathlib.Path, seal: str, frozen: Mapping, solver: pathlib.Path, store: pathlib.Path, fresh: bool = False) -> pathlib.Path:
    """The folder with what both checks say about the evidence of an attempt. Every check that ran is kept, with its logs."""
    if sha256(solver.read_bytes()) != frozen["solver"]["sha256"]:
        raise Unfinished("the solver here is not the one that was frozen")
    identity = {"attempt": folder.name, "seal": seal, "policy": policy(), "frozen": series.digest(frozen), "solver": frozen["solver"]["sha256"]}
    place = store / folder.name
    if not fresh and (earlier := _earlier(place, identity)):
        return earlier
    record, name = load_json(folder / "record.json"), name_of(folder)
    limits, entry = frozen["plan"]["budgets"][record["budget"]], series.entries(frozen)[name]
    case, kept, native = case_file(entry), place / _stamp(), "--native" in frozen["commands"]["verify"]
    with tempfile.TemporaryDirectory() as scratch:
        out = pathlib.Path(scratch) / "check"
        out.mkdir()
        found = {"identity": identity, "checks": ask(folder / "bundle", case, out, str(solver), limits["jobs"], limits["seconds"], native)}
        if entry["expected"] == UNKNOWN and record["run"]["exit status"] == STATUS[UNKNOWN]:
            found[AGAIN] = repeated(name, limits, frozen, out, str(solver))
        (out / "check.json").write_text(json.dumps(found, indent=1) + "\n")
        write_seal(out)
        _MADE_HERE.add(sealed(out))
        place.mkdir(parents=True, exist_ok=True)
        shutil.copytree(out, kept)
    return kept


def objections(checks: Mapping, evidence: Mapping, entry: Mapping, solver: Mapping) -> Iterator[str]:
    """What keeps the two checks from bearing out the verdict of the evidence."""
    verdict = evidence["verdict"]
    about = {
        "verdict": verdict,
        "held against a case": True,
        "case sha256": entry["case file"]["sha256"],
        "bundle sha256": evidence["manifest sha256"],
        "solver": dict(solver),
    }
    for name in CHECKS:
        found = checks[name]
        if not found["accepted"] or found["problems"]:
            yield from (f"the check {name} says: {problem}" for problem in found["problems"][:3] or ["not accepted"])
            continue
        yield from (f"the check {name} was about another {key}" for key, value in about.items() if found[key] != value)
        if verdict == EQUIVALENT:
            if found["exit status"]:
                yield f"the check {name} ended with status {found['exit status']}"
            if not found["queries"]:
                yield f"the check {name} asked nothing"
            for claim in entry["needs"]:
                # An obligation of another claim may be open. The report then says that this claim is not shown.
                if claim not in found["claims"] or found["lacking"][claim]:
                    yield f"the check {name} does not show {claim}: {(found['lacking'].get(claim) or ['it does not say why'])[0]}"
    if not all(checks[name]["accepted"] for name in CHECKS):
        return
    alone, again = (checks[name] for name in CHECKS)
    if not again["lifted again"]:
        yield "the programs were not lifted again"
    if verdict == DIFFERENT:
        # Without an engine for the machine code a difference has to stay open.
        if alone["exit status"] != STATUS[UNKNOWN]:
            yield f"the check {CHECKS[0]} claims to have confirmed a difference"
        agree = {line["side"] for line in again["replays"] if line["independent"] and line["result"] == "agrees"}
        if again["exit status"] or again["doubt"] or agree != {"left", "right"}:
            yield "no independent engine confirms the difference on both programs"
        yield from again["open"]
        # A fault that stops one function on another input is no part of the verdict. But nobody may settle a doubt about it by looking away.
        # That does not go for an input that no engine can run, such as one with an address that no process can use.
        if (fault := again.get("signal contrast")) and fault["doubt"] and not fault["not run"]:
            yield f"on another input {fault['what']}, but {fault['doubt']}"


def claim(evidence: pathlib.Path, entry: Mapping, solver: pathlib.Path) -> str:
    """Whether the authors' claim follows from a proof, or what the proof does not show. The solver is asked now, about what stands in the evidence."""
    try:
        import transfer  # Only a proof needs it. A part of this repository without it, such as the script of the third review makes, can judge all the rest.
    except ModuleNotFoundError as problem:
        raise Unfinished(f"nobody can ask whether the authors' claim follows: {problem}") from problem
    if contracts.contract(entry["case"]).digest != entry["contract"]["sha256"]:
        return f"the contract of {entry['case']} is not the one that was frozen"
    found = transfer.implied(entry["case"], bundle.read(evidence).problem, find_bitwuzla(str(solver)))
    if silent := [asked for asked in found["questions"].values() if asked["answer"] not in (SAT, UNSAT)]:
        raise Unfinished(f"the solver says {silent[0]['answer']} about the authors' claim: {silent[0]['says']}")
    return FOLLOWS if found["holds"] else f"the proof shows less than the authors claim: {found['lost'][0]}"


# --------------------------------------------------------------- the judgement


def judge(folder: pathlib.Path, frozen: Mapping, solver: Callable[[], pathlib.Path], store: pathlib.Path, fresh: bool = False) -> dict:
    """What an attempt shows, held against the record of its series. Nobody looks for the solver before there is evidence to check with it.

    A reason names no place on this machine. So the same evidence gets the same answer wherever somebody unpacks it.
    """

    def told(problem: object) -> str:
        return str(problem).replace(f"{folder}/", "").replace(f"{ROOT}/", "")

    if not (folder / SEAL).is_file():
        return unsealed(folder)
    try:
        seal = sealed(folder)
        record = recorded(folder, frozen)
        if ended := ending(folder, record["run"]):
            return ended
        evidence, entry = evidence_of(folder, record, frozen), series.entries(frozen)[name_of(folder)]
        check = checked(folder, seal, frozen, solver(), store, fresh)
        found = load_json(check / "check.json")
        checks = found["checks"]
        if problems := [told(problem) for problem in objections(checks, evidence, entry, frozen["solver"])]:
            return {"state": INVALID, "reason": problems[0], "problems": problems, "check": check.name}
        about = {CLAIM: claim(folder / "bundle", entry, solver())} if evidence["verdict"] == EQUIVALENT and of_the_authors(entry) else {}
        if AGAIN in found:
            about[AGAIN] = SAME if fits(found[AGAIN], entry) else f"today the tool says {found[AGAIN]['verdict']}: {found[AGAIN]['reason']}"
    except (Unfinished, SolverMissing) as problem:
        return {"state": UNCHECKED, "reason": told(problem)}
    except (Contradiction, OSError, ValueError, KeyError, TypeError, AttributeError) as problem:
        return {"state": INVALID, "reason": f"there is no {problem}" if isinstance(problem, KeyError) else told(problem)}
    again = checks[CHECKS[1]]
    return {
        "state": FINISHED,
        "verdict": evidence["verdict"],
        "reason": evidence["reason"],
        "claims": again["claims"],
        #: How many obligations of each other claim are open.
        "open": {claim: len(lacks) for claim, lacks in again["lacking"].items() if lacks} if evidence["verdict"] == EQUIVALENT else {},
        "obligations": again["queries"],
        "assistance": entry["assistance"],
        **about,
        "check": check.name,
    }


def counts(judged: Mapping, entry: Mapping) -> bool:
    """Whether an attempt gives the answer that its comparison should have, by itself, with evidence that holds, to the whole question."""
    right = judged["state"] == FINISHED and fits(judged, entry)
    return right and judged["assistance"] == series.AUTOMATIC and not barred(entry) and not short(judged, entry) and not hearsay(judged, entry)


def fits(said: Mapping, entry: Mapping) -> bool:
    """Whether an answer is the one that a comparison needs. In a few it is UNKNOWN, and then the reason has to be the one on record."""
    return said["verdict"] == entry["expected"] and entry.get("because", "") in said["reason"]


def hearsay(judged: Mapping, entry: Mapping) -> str:
    """Why an UNKNOWN shows nothing where it would be the right answer, or nothing. It counts only if the tool still says so."""
    if entry["expected"] != UNKNOWN:
        return ""
    said = judged.get(AGAIN, "nobody has asked the tool again")
    return "" if said == SAME else said


def of_the_authors(entry: Mapping) -> bool:
    """Whether the paper claims something about a comparison. It says nothing about the further cases and our variants."""
    return "for" not in entry and entry["variant"] is None


def short(judged: Mapping, entry: Mapping) -> str:
    """Why an answer shows less than the authors claim, or nothing. If it does not say that all of the claim follows, that is a reason."""
    if not of_the_authors(entry):
        return ""  # The paper says nothing about it.
    said = judged.get(CLAIM, "nobody has asked the solver whether the authors' claim follows from it")
    return "" if said == FOLLOWS else said


def barred(entry: Mapping) -> str:
    """Why no attempt at a comparison can count, whatever its answer is."""
    # Before these were written down, no case could ask for any.
    if waived := " and ".join(f"the {side} function may change {', '.join(names)}" for side, names in entry.get("exceptions", {}).items()):
        return f"{waived}, against the calling convention"
    return _narrower(entry)


def _narrower(entry: Mapping) -> str:
    """Why a proof for this case file would not show what the authors claim, by the record that ``transfer.py`` writes and ``make parity-recheck`` renews.

    If the record says that it would, that alone gives no credit. ``claim`` asks again for each proof.
    """
    if not of_the_authors(entry):
        return ""  # The paper says nothing about it.
    found = load_json(TRANSFER)["comparisons"].get(entry["case"], {}) if TRANSFER.is_file() else {}
    if (found.get("contract"), found.get("case")) != (entry["contract"]["sha256"], entry["case file"]["sha256"]):
        return f"nobody has shown that {entry['case file']['path']} asks for all that the authors claim"
    return "" if found["holds"] else f"{entry['case file']['path']} asks for less than the authors claim: {found['lost'][0]}"
