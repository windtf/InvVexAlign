#!/usr/bin/env python3
"""Run InvVexAlign on the comparisons, and keep everything that a run leaves behind.

    python3 parity/candidate.py run CASE...                 these comparisons, one after another
    python3 parity/candidate.py run CASE --variant NAME     the same comparison with one program replaced
    python3 parity/candidate.py run --requested | --public | --paper | --further
                                                            all that the series asks for, the twenty public ones, all 59, or
                                                            the cases of further.toml, which are not among them
    python3 parity/candidate.py run --paper --pending       only those that this series has not settled. --dry-run just lists them
    python3 parity/candidate.py show [CASE...]              what every attempt shows today, and which one counts
    python3 parity/candidate.py collect                     add the attempts of this machine to the ledger, and pack them
    python3 parity/candidate.py check [CASE...]             unpack every attempt on record and judge it afresh
    python3 parity/candidate.py check --record              and write down what came out, with both versions of the tool
    python3 parity/candidate.py fetch [--series NAME]       get the packed files that were published elsewhere, of one series or of all
    python3 parity/candidate.py publish --ledger-at C --packs-at C
                                                            write the inventory of a series that is on record in some commits

An attempt is what a user would do, in a new process: ``aligncheck verify`` with the case file. The
tool keeps nothing from one process to the next, so every attempt starts cold. Nothing tells it which
answer is expected.

Each attempt gets a line in the launches of its series before it starts, and a folder of its own under
.tools/parity/candidate, named after its time, case and series. Neither is ever overwritten. What an
attempt shows is for judge.py to say, which believes nothing that the folder says about itself. plan.toml
has the budgets, and says when a case gets a second attempt.

``collect`` adds to attempts/candidate/SERIES.json how each run ended by its own account, and the digest
of its packed file. A row stays as it is from then on. What the judge made of it goes into another file,
validated/SERIES-RULES.json, which names the version of the tool that ran and the one that checked.

``standing`` is the only place that says what counts. The report, ``show``, ``--pending`` and the end of
a batch all ask it. An attempt counts if history.py knows where it came from, if its packed file is here
with the right digest, if somebody has checked it by today's rules, and if it holds now: ``standing``
judges it once more, in this process, from the packed file, and asks the solver whether the authors' claim
follows from it. A verdict in a ledger is only what a run once said, an answer in ``validated`` is only what
a check once found, and transfer.json only has what the solver once said about the case files. None of them
gives credit or keeps a comparison from running. Where the record of a check says something else than the evidence does today, that
is a problem with a name, and the evidence decides.

``check`` does the same for every attempt on record, and also says which comparison has nothing to show. A
record that is wrong stays as it is, and ``--record`` writes a second one next to it.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import dataclasses
import datetime
import importlib.metadata
import json
import lzma
import os
import pathlib
import platform
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence

import contracts
import history
import judge
import series
from history import USUAL, Entry, History, HistoryError, Missing, Places
from judge import CRASHED, DIFFERENT, EQUIVALENT, FINISHED, INVALID, UNCHECKED, UNKNOWN
from series import PLAN, ROOT, SOURCES, TRIAL, sha256

import cases
from invexalign import bundle
from invexalign.bundle import load_json
from invexalign.smtlib import operations

#: Nobody can say what became of an attempt, or only that nothing is left of it, or its packed file is not here.
MISSING, LOST, UNAVAILABLE = "missing", "lost", "unavailable"
CONTRARY = "two attempts contradict each other"
FALSE_VERDICT = "there is no answer to this comparison"
#: Files in parity/ that only keep what came out. A change in one of them does not change any attempt.
OUTPUTS = ("parity/attempts", "parity/validated", "parity/published", "parity/frozen.json", "parity/report.json")
#: How many attempts this process judges at a time. The command line can say something else.
AT_ONCE = 1


# ------------------------------------------------------------------- running


def known(case: str, variant: str | None = None) -> str:
    """The name of one of the 59 comparisons, of a variant, or of a further case. A name that nobody has defined is an error."""
    name = f"{case}-{variant}" if variant else case
    if case in cases.FURTHER and variant is None:
        return case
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


def changed() -> bool:
    """Whether this checkout differs from its commit in anything that an attempt or its judge uses."""
    return bool(_said("git", "status", "--porcelain", "--", "src", "parity", *(f":(exclude){path}" for path in OUTPUTS)))


def attempt(name: str, budget: str, frozen: Mapping, places: Places = USUAL, say: Callable[[str], None] = print) -> pathlib.Path:
    """One comparison from the case file to its evidence, in a new folder."""
    solver, limits, commit = solver_here(), frozen["plan"]["budgets"][budget], _said("git", "rev-parse", "HEAD")
    folder = _started(name, budget, frozen, commit, places)
    judge.begin(folder)
    today = series.now(frozen["series"])
    record = {
        "schema": 2,
        "attempt": folder.name,
        "series": frozen["series"],
        "frozen sha256": series.digest(frozen),
        "folder": str(folder),
        "budget": budget,
        # What is here, whatever the frozen record says. The judge compares the two.
        "comparison": series.entries(today)[name],
        "tool": {**today["tool"], "packages": {package: importlib.metadata.version(package) for package in today["tool"]["packages"]}},
        "solver": {"name": "bitwuzla", "version": _said(str(solver), "--version"), "sha256": sha256(solver.read_bytes())},
        "revision": {"commit": commit, "changed since": changed()},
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


def _started(name: str, budget: str, frozen: Mapping, commit: str, places: Places) -> pathlib.Path:
    """The new folder of an attempt, after its line among the launches. If another process took the name in this very second, the next one has another."""
    while True:
        folder = places.work / "attempts" / f"{_stamp()}-{name}-{frozen['series']}"
        with contextlib.suppress(FileExistsError):
            if not folder.exists():
                if frozen["series"] != TRIAL:
                    history.launch(frozen["series"], frozen, {"attempt": folder.name, "comparison": name, "budget": budget, "commit": commit}, places)
                folder.mkdir(parents=True)
                return folder
        time.sleep(0.1)


def _stamp() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")


# ------------------------------------------------------------------ the plan


def chosen(name: str) -> dict:
    """The record that an attempt of today has to follow. A series for something else is refused, because its attempts could never count."""
    if name == TRIAL:
        return series.now(TRIAL)
    record = series.frozen(name)
    if not series.of_this_tool(record):
        raise series.SeriesError(
            f"the series {name} was frozen for another version of the tool. "
            f"Freeze a new one with series.py, or say --series {TRIAL} for a run that never counts"
        )
    if other := series.differences(record, series.now(name)):
        raise series.SeriesError(f"the series {name} was frozen for something else than what is here: {', '.join(other)}")
    return record


def judged(folder: pathlib.Path, frozen: Mapping, places: Places = USUAL, fresh: bool = False) -> dict:
    return judge.judge(folder, frozen, solver_here, places.work / "checks", fresh)


def over(answer: Mapping, frozen: Mapping) -> bool:
    """Whether the plan has nothing more to try after such an attempt."""
    retry = frozen["plan"]["retry"]
    return answer["verdict"] not in retry["verdicts"] if answer["state"] == FINISHED else answer["state"] not in retry["states"]


def run(name: str, frozen: Mapping, places: Places = USUAL, say: Callable[[str], None] = print) -> dict:
    """Attempts with one budget after the other, until one settles the case."""
    answer: dict = {}
    for budget in frozen["plan"]["order"]:
        answer = judged(attempt(name, budget, frozen, places, say), frozen, places)
        say(f"  {answer['state']}: {answer.get('verdict') or answer['reason']}{', checked twice' if answer['state'] == FINISHED else ''}")
        # UNKNOWN is the right answer to a few questions, and then a longer search has nothing to add.
        if over(answer, frozen) or judge.counts(answer, series.entries(frozen)[name]):
            break
    return answer


# ------------------------------------------------------------ what counts


def decision(name: str, frozen: Mapping, answers: Iterable[tuple[str, str, Mapping]]) -> dict:
    """What the attempts of one comparison come to. Each has a name, a budget and an answer.

    The first one that counts is reported, in the order of the budgets and then of time. But two answers that contradict
    each other settle nothing, whatever came first. That also holds for an answer that is on record and cannot be
    checked now, because its packed file is gone or damaged, and for one that an earlier check has recorded and that the
    evidence does not show today. Such an answer never counts, but it can stand against others. Where UNKNOWN is right,
    every other verdict is false, so one of them alone stands against all attempts. And nothing is settled as long as
    nobody can say what became of an attempt.
    """
    entry, order = series.entries(frozen)[name], frozen["plan"]["order"]
    rows = sorted(answers, key=lambda row: (order.index(row[1]) if row[1] in order else len(order), row[0]))
    definite: dict[str, str] = {}
    for one, _, answer in rows:
        for said in (answer.get("verdict") if answer["state"] == FINISHED else answer.get("reported"), answer.get("once recorded")):
            if said in (EQUIVALENT, DIFFERENT):
                definite.setdefault(said, one)
    excluded = {one: why for one, _, answer in rows if (why := _why_not(answer, entry))}
    if entry["expected"] == UNKNOWN:
        for one, _, answer in rows:
            for said in answer.get("ever recorded", ()):
                definite.setdefault(said, one)
    if entry["expected"] == UNKNOWN and definite:
        false = " and ".join(f"{one} came to {said}" for said, one in definite.items())
        return {"counts": None, "why": f"{FALSE_VERDICT}: {false}", "excluded": excluded}
    if len(definite) > 1:
        who = sorted(set(definite.values()))
        why = f"{CONTRARY}: {' and '.join(who)}" if len(who) > 1 else f"two checks of {who[0]} contradict each other"
        return {"counts": None, "why": why, "excluded": excluded}
    if gone := [one for one, _, answer in rows if answer["state"] == MISSING]:
        return {"counts": None, "why": excluded[gone[0]], "excluded": excluded}
    first = next((one for one, _, answer in rows if judge.counts(answer, entry)), None)
    why = "" if first else excluded[rows[-1][0]] if rows else "no attempt"
    return {"counts": first, "why": why, "excluded": excluded}


def _why_not(answer: Mapping, entry: Mapping) -> str:
    """Why an attempt does not count, or nothing if it does."""
    if judge.counts(answer, entry):
        return ""
    if answer["state"] != FINISHED:
        return f"{answer['state']}: {answer['reason']}"
    if not judge.fits(answer, entry):
        return f"{answer['verdict']}: {answer['reason']}"
    if answer["assistance"] != series.AUTOMATIC:
        return f"the search was {answer['assistance']}"
    return judge.barred(entry) or judge.short(answer, entry) or judge.hearsay(answer, entry)


def standing(name: str = PLAN["series"], places: Places = USUAL, only: Iterable[str] | None = None, past: History | None = None) -> dict:
    """What the attempts of a series come to today. Nothing else decides what counts, neither for the report nor for the next run.

    Every answer here was found by this process. It starts from the packed file of an attempt, or from its folder if it is
    only on this machine, and has it judged. If the packed file is not here, or was changed, or if nobody has checked it by
    today's rules, the attempt does not count. What that earlier check has written down is held against the new answer. It
    is no source for anything that is shown or counted.
    """
    past = past or history.gather(name, places)
    every = series.entries(past.frozen)
    names, record = list(every if only is None else only), record_of(name, past.frozen, places)
    mine = [entry for entry in past.entries.values() if entry.comparison in names or entry.comparison not in every]
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as crew:
        today = dict(zip([entry.attempt for entry in mine], crew.map(lambda entry: _today(entry, past, record, places), mine), strict=True))
    disputed = _disputed(record, past, {one: seen for one, seen in today.items() if seen.found or seen.answer["state"] == UNCHECKED})
    rows, answers = [], {}
    for entry in mine:
        seen = today[entry.attempt]
        budget, answer = entry.budget or (_budget(entry.folder) if entry.folder else ""), dict(seen.answer)
        # When somebody checked it is on that record alone. It is only worth something if the rest of the record is right.
        day = {"checked": record.rows[entry.attempt]["checked"]} if seen.found and entry.attempt not in disputed else {}
        rows.append({"attempt": entry.attempt, "comparison": entry.comparison, "budget": budget, **_record(entry), **seen.said, **answer, **day})
        answers.setdefault(entry.comparison, []).append((entry.attempt, budget, _with_the_past(answer, entry, record)))
    wrong = {one: [*disputed.get(one, ()), *(today[one].apart if one in today else ())] for one in dict.fromkeys((*disputed, *today))}
    decisions = {}
    for one in names:
        lines = [*record.problems, *(line for attempt, _, _ in answers.get(one, ()) for line in wrong[attempt])]
        decisions[one] = {**decision(one, past.frozen, answers.get(one, [])), **({"disputed": lines} if lines else {})}
    if stale := _stale(name, past):
        decisions = {one: {**row, "counts": None, "why": stale} for one, row in decisions.items()}
    return {
        "series": name,
        "requested": past.requested,
        "published in": past.inventory["ledger"]["commit"] if past.inventory else None,
        "checked by": record.checkers(),
        "problems": [*past.problems, *([stale] if stale else []), *record.problems, *(line for lines in wrong.values() for line in lines)],
        "attempts": rows,
        "decisions": decisions,
    }


def _with_the_past(answer: Mapping, entry: Entry, record: Record) -> dict:
    """An answer of today, next to what was on record about the attempt before: by the last check, and by the ledger or any check at all."""
    ledgers = [row.get("verdict") for row in (entry.published, entry.row) if row]
    ever = [said for said in dict.fromkeys([*ledgers, *record.verdicts(entry.attempt)]) if said in (EQUIVALENT, DIFFERENT)]
    once = record.verdict(entry.attempt)
    return {**answer, **({"once recorded": once} if once else {}), **({"ever recorded": ever} if ever else {})}


def _stale(name: str, past: History) -> str:
    """Why no attempt of a series speaks for what is here, or nothing.

    A later version of the tool can check the attempts of the current series, and accept them. It has still not run anything
    itself. The series of the past are something else: they speak for the version that they name, and no table counts them.
    """
    if past.closed and series.current(name):
        return f"the series {name} was frozen for another version of the tool"
    return _apart(name, past) if past.apart else ""


def _apart(name: str, past: History) -> str:
    return f"the series {name} was frozen for something else than what is here: {', '.join(past.apart)}"


#: What a run says about itself, in a row of the ledger. No decision rests on it, and ``standing`` shows what the packed file says instead.
SAID = ("commit", "used", "counters", "abstract operations", "kinds of facts", "never entered")


def _record(entry: Entry) -> dict:
    """What is on record about an attempt, and what its run said."""
    if entry.row is None:
        return {"on record": False, **(_said_by(entry.folder) if entry.folder else {})}
    said = {key: entry.row[key] for key in ("state", "verdict", "reason") if entry.row.get(key) is not None}
    return {"on record": True, "its run said": said, **{key: entry.row[key] for key in (*SAID, "pack") if entry.row.get(key) is not None}}


def _reported(entry: Entry) -> dict:
    """The verdict on record of an attempt that nobody can check now. It proves nothing, but it can contradict another one."""
    said = (entry.published or entry.row or {}).get("verdict")
    return {"reported": said} if said else {}


@dataclasses.dataclass(frozen=True)
class Seen:
    """What this process has found out about an attempt."""

    answer: Mapping
    #: What goes on record about it, if it was judged from its packed file.
    found: Mapping = dataclasses.field(default_factory=dict)
    #: Whether the run has left a complete record, which shows how it ended.
    whole: bool = False
    #: Where its row in the ledger does not say what the packed file says.
    apart: tuple[str, ...] = ()
    #: What the packed file says about the run itself, such as its time and the operations without a meaning.
    said: Mapping = dataclasses.field(default_factory=dict)


def _today(entry: Entry, past: History, record: Record, places: Places) -> Seen:
    """What an attempt shows today, or why nobody can say it."""
    row, reported = entry.row, _reported(entry)
    if row is None and entry.folder is None:
        return Seen({"state": MISSING, "reason": (entry.problems or ["it was started, and there is no evidence of it here"])[0]})
    if entry.problems or past.problems:
        return Seen({"state": INVALID, "reason": (entry.problems or past.problems)[0], **reported})
    if row is None:
        return Seen(judged(entry.folder, past.frozen, places))  # type: ignore[arg-type]
    if row["state"] == LOST:
        return Seen({"state": LOST, "reason": row["reason"]})
    try:
        data = history.packed(entry, past.inventory, places)
        if record.rows.get(entry.attempt, {}).get("pack sha256") != row["pack"]["sha256"]:
            return Seen({"state": UNCHECKED, "reason": "nobody has checked it by today's rules. `candidate.py check --record` does", **reported})
        return _from_pack(entry, data, past.frozen)
    except HistoryError as problem:
        return Seen({"state": UNAVAILABLE if isinstance(problem, Missing) else INVALID, "reason": str(problem), **reported})


#: What this process has found out about packed files. It is nowhere but in its memory, so no file can add to it, and it ends with the process.
_SEEN: dict[str, Seen] = {}


def _from_pack(entry: Entry, data: bytes, frozen: Mapping) -> Seen:
    """What a packed file shows by today's rules. A process judges the same file once."""
    if (key := _identity(entry, data, frozen)) not in _SEEN:
        with tempfile.TemporaryDirectory() as scratch:
            seen = _afresh(entry, history.unpack(data, entry.attempt, pathlib.Path(scratch) / entry.attempt), frozen, None)
        if seen.answer["state"] == UNCHECKED:  # Perhaps the checks can run the next time.
            return seen
        _SEEN[key] = seen
    return _SEEN[key]


def _identity(entry: Entry, data: bytes, frozen: Mapping) -> str:
    """Everything that decides what a check of a packed file finds: the file, whose it is, what its run had to be, the rules and the checker."""
    parts = [entry.attempt, sha256(data), entry.row, series.digest(frozen), judge.policy()]
    return sha256(json.dumps(parts, sort_keys=True).encode())


def decided(names: Iterable[str], frozen: Mapping, places: Places = USUAL) -> dict[str, dict]:
    """The decision about each of some comparisons."""
    return standing(frozen["series"], places, names)["decisions"]


def _budget(folder: pathlib.Path) -> str:
    try:
        return str(load_json(folder / "record.json")["budget"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


# ---------------------------------------------------------------- the ledger


def outcome(folder: pathlib.Path) -> dict:
    """How a run ended by its own account. What this is worth is for the judge to say."""
    if not (folder / judge.SEAL).is_file():
        return judge.unsealed(folder)
    try:
        if ended := judge.ending(folder, load_json(folder / "record.json")["run"]):
            return ended
        result = load_json(folder / "bundle" / "result.json")
        return {"state": FINISHED, "verdict": str(result["verdict"]), "reason": str(result["reason"])}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as problem:
        return {"state": CRASHED, "reason": f"its own files cannot be read: {problem}"}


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


def collect(name: str = PLAN["series"], places: Places = USUAL, packs: pathlib.Path | None = None, lost: Sequence[str] = ()) -> dict:
    """Add the attempts of this machine to the ledger of their series, and pack them. Whatever is in the ledger stays as it is.

    The answer has the ledger, the attempts that are new in it, and what is still open. If any record of the past does
    not fit, nothing is written. Another process that collects the same series waits until this one is done. If both
    read the old ledger, whoever writes last would take out what the other one has added.
    """
    with history.locked(places.work / f"{name}.lock"):
        return _collect_alone(name, places, packs, lost)


def _collect_alone(name: str, places: Places, packs: pathlib.Path | None, lost: Sequence[str]) -> dict:
    past = history.gather(name, places)
    if wrong := [*past.problems, *(problem for entry in past.entries.values() for problem in entry.problems)]:
        raise HistoryError(f"nothing was written. {wrong[0]}")
    for entry in past.entries.values():
        if entry.folder and entry.row is None and judge.busy(entry.folder):
            raise HistoryError(f"nothing was written. {entry.attempt} is still running")
        # A copy of an attempt on record is that attempt. If it differs, one of the two is not what ran.
        if entry.folder and entry.row and not (entry.row.get("pack") and history.same(entry.folder, history.packed(entry, past.inventory, places))):
            raise HistoryError(f"nothing was written. {entry.attempt} is on record, and its folder on this machine has something else")
    before = past.ledger
    rows = {row["attempt"]: row for row in before["attempts"]} if before else {}
    new, folder = [], packs or places.work / "packs"
    checks = _validation(name, past.frozen, places)
    for one in lost:
        entry = past.entries.get(one)
        if entry is None or entry.row is not None or entry.folder is not None:
            raise HistoryError(f"nothing was written. {one} is not an attempt that was started and left nothing here")
        if there := [path for folder in places.packs if (path := folder / f"{one}.tar.xz").is_file()]:
            raise HistoryError(f"nothing was written. {one} is not lost, because its packed file is here: {there[0]}")
        said = f"it was started, and on {datetime.date.today().isoformat()} somebody said that nothing is left of it"
        rows[one] = {"attempt": one, "comparison": entry.comparison, "budget": entry.budget, "state": LOST, "reason": said, "commit": entry.launch["commit"]}  # type: ignore[index]
        new.append(one)
    mine = [entry for entry in past.entries.values() if entry.row is None and entry.folder is not None]
    for entry in mine:
        if os.path.lexists(path := folder / f"{entry.attempt}.tar.xz"):
            _taken(entry, path, "nothing was written")
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as crew:
        for entry, answer in zip(mine, crew.map(lambda entry: judged(entry.folder, past.frozen, places), mine), strict=True):
            check = places.work / "checks" / entry.attempt / answer["check"] if "check" in answer else None
            data = _packed(entry, folder / f"{entry.attempt}.tar.xz", history.pack(entry.folder, check, places.work))
            start = {"commit": entry.launch["commit"]} if entry.launch else {}
            row = {"attempt": entry.attempt, "comparison": entry.comparison, "budget": entry.budget, **outcome(entry.folder)}
            rows[entry.attempt] = {**row, **start, **_said_by(entry.folder), "pack": {"sha256": sha256(data), "bytes": len(data)}}
            checks["attempts"][entry.attempt] = _signed(_found(entry.folder, rows[entry.attempt], answer, check), checks)
            new.append(entry.attempt)
    left = [e.attempt for e in past.entries.values() if e.row is None and e.folder is None and e.attempt not in lost]
    found = before
    if new:
        # The ledger comes last. If something stops this before, the old one still stands, and the next try finds the packed files.
        history.put(_validation_file(name, places), _text({**checks, "attempts": dict(sorted(checks["attempts"].items()))}))
        found = {"schema": 2, "series": name, "frozen sha256": series.digest(past.frozen), "attempts": [rows[one] for one in sorted(rows)]}
        history.put(places.ledger(name), _text(found))
    return {"ledger": found or {"attempts": []}, "new": sorted(new), "open": left}


def _packed(entry: Entry, path: pathlib.Path, data: bytes) -> bytes:
    """Put a packed file at its place, and say which one is there now. Nothing is ever written over."""
    try:
        history.create(path, data)
    except FileExistsError:
        return _taken(entry, path, "the ledger stays as it was")
    return data


def _taken(entry: Entry, path: pathlib.Path, so_far: str) -> bytes:
    """The packed file that is at a place already.

    An earlier ``collect`` may have been stopped before it came to the ledger, or another one is just as far. Then the
    file has this very attempt, byte for byte, and stays. Anything else is not for this program to judge or to remove.
    """
    try:
        if path.is_file() and not path.is_symlink() and history.same(entry.folder, data := path.read_bytes()):  # type: ignore[arg-type]
            return data
    except (OSError, EOFError, ValueError, lzma.LZMAError, tarfile.TarError):
        pass  # It is no packed file.
    raise HistoryError(f"{so_far}. {entry.attempt} is not packed, because its place is taken. Whatever is at {path} stays as it is")


def _text(data: Mapping) -> bytes:
    return (json.dumps(data, indent=1) + "\n").encode()


# ----------------------------------------------------- what today's rules found


def _validation_number(path: pathlib.Path, stem: str) -> int | None:
    match = re.fullmatch(rf"{re.escape(stem)}\.([2-9]|[1-9]\d+)\.json", path.name)
    return int(match.group(1)) if match else None


def _validation_files(name: str, places: Places) -> list[pathlib.Path]:
    """Where the checks by today's rules are on record. A second file corrects the first one, which stays as it was, and so on."""
    first = places.validated / f"{name}-{judge.policy()[:12]}.json"
    numbered = []
    if places.validated.is_dir():
        for path in places.validated.glob(f"{first.stem}.*.json"):
            if (number := _validation_number(path, first.stem)) is not None and path.is_file():
                numbered.append((number, path))
    return [first, *(path for _, path in sorted(numbered))]


def _validation_file(name: str, places: Places) -> pathlib.Path:
    return _validation_files(name, places)[-1]


def _head(name: str, frozen: Mapping) -> dict:
    """Which version of the tool checks, and by which rules. The attempts say which version made them."""
    solver = solver_here()
    return {
        "schema": 1,
        "series": name,
        "frozen sha256": series.digest(frozen),
        "policy sha256": judge.policy(),
        "checker": {
            "commit": _said("git", "rev-parse", "HEAD"),
            "changed since": changed(),
            "source sha256": series.source_digest(),
            "solver": {"name": "bitwuzla", "version": _said(str(solver), "--version"), "sha256": sha256(solver.read_bytes())},
            "python": platform.python_version(),
            "packages": {package: importlib.metadata.version(package) for package in series.LIFTING},
        },
    }


@dataclasses.dataclass(frozen=True)
class Record:
    """What earlier checks by exactly today's rules have written down about a series. Anybody can edit it, so nothing counts because of it."""

    path: pathlib.Path
    table: Mapping | None = None
    problems: tuple[str, ...] = ()
    #: The records that this one corrects, the first one first.
    corrected: tuple[Record, ...] = ()

    @property
    def rows(self) -> Mapping[str, Mapping]:
        return self.table["attempts"] if self.table else {}

    def verdict(self, attempt: str) -> str | None:
        """The verdict that such a check wrote down."""
        answer = self.rows[attempt]["answer"] if attempt in self.rows else {}
        return answer.get("verdict") if answer.get("state") == FINISHED else None

    def verdicts(self, attempt: str) -> list[str]:
        """The verdict of every such check, also of one that a later check has corrected."""
        return [said for record in (*self.corrected, self) if (said := record.verdict(attempt))]

    def checkers(self) -> dict | None:
        """The rules of these checks, and each version of the tool that made some of them."""
        if self.table is None:
            return None
        versions = {json.dumps(row["checker"], sort_keys=True): row["checker"] for row in self.rows.values()}
        return {"rules sha256": judge.policy(), "source sha256": series.source_digest(), "versions": [versions[one] for one in sorted(versions)]}


#: What each row of such a record has.
CHECKED = {"comparison": str, "pack sha256": str, "producer": dict, "checked": str, "answer": dict, "checks": dict, "checker": dict}


def record_of(name: str, frozen: Mapping, places: Places = USUAL) -> Record:
    """The record of the checks by exactly today's rules. One by other rules, or for another frozen record, says nothing."""
    *corrected, newest = (_record_in(path, name, frozen) for path in _validation_files(name, places))
    return dataclasses.replace(newest, corrected=tuple(corrected))


def _record_in(path: pathlib.Path, name: str, frozen: Mapping) -> Record:
    if name == TRIAL or not path.is_file():
        return Record(path)
    try:
        found = history.table(path)
        mine = (series.digest(frozen), judge.policy(), frozen["solver"]["sha256"])
        if (found["frozen sha256"], found["policy sha256"], found["checker"]["solver"]["sha256"]) != mine:
            return Record(path)
        for one, row in found["attempts"].items():
            for key, kind in CHECKED.items():
                judge.need(isinstance(row.get(key), kind), f"it does not say {key!r} about {one}")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as problem:
        what = f"there is no {problem}" if isinstance(problem, KeyError) else str(problem)
        return Record(path, problems=(f"validated/{path.name} cannot be read, so nothing in it counts: {what}",))
    return Record(path, found)


def _validation(name: str, frozen: Mapping, places: Places) -> dict:
    """The record for today's rules, to which more can be added."""
    return {**_head(name, frozen), "attempts": dict(record_of(name, frozen, places).rows)}


#: What can differ between two checks with the same rules, the same source of the tool and the same solver.
VERSION = ("commit", "changed since", "python", "packages")


def _signed(found: Mapping, head: Mapping) -> dict:
    """What a check found, with the version that made this check. The next one adds to the same record, and may come from a later commit."""
    return {**found, "checker": {key: head["checker"][key] for key in VERSION}}


#: What the record keeps of each report. The whole report and its log are in the packed file, or where ``--keep`` put them.
REPORTED = ("exit status", "accepted", "verdict", "claims", "queries", "reproduced", "discharged", "structure", "obligations")
REPORTED += ("held against a case", "lifted again", "problems", "doubt", "open", "replays")
#: Only a report that met such a finding has this part.
FINDING = "signal contrast"


#: Where today's answer is not the one that an old ledger has.
OTHER = "not as in the ledger"


def _found(folder: pathlib.Path, row: Mapping, answer: Mapping, check: pathlib.Path | None) -> dict:
    """What a check found about an attempt, next to who made the attempt."""
    try:
        record = load_json(folder / "record.json")
        producer = {"commit": record["revision"]["commit"], "source sha256": record["tool"]["source sha256"]}
    except (OSError, ValueError, KeyError, TypeError):
        producer = {}
    reports = load_json(check / "check.json")["checks"] if check else {}
    return {
        "comparison": row["comparison"],
        "pack sha256": row["pack"]["sha256"],
        "producer": producer,
        "checked": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "answer": {key: value for key, value in answer.items() if key != "check"},
        "checks": {
            name: {
                **{key: said[key] for key in (*REPORTED, *([FINDING] if FINDING in said else []))},
                "lacking": {claim: len(lacks) for claim, lacks in said["lacking"].items()},
            }
            for name, said in reports.items()
        },
    }


def changes(row: Mapping, answer: Mapping) -> dict[str, list]:
    """Where today's answer is not the one that an old ledger has, with both. Those ledgers kept the judge's answer in their rows."""
    then = {key: row[key] for key in ("state", "verdict", "reason", "claims", "open", "obligations", "assistance") if key in row}
    return {key: [then[key], answer.get(key)] for key in then if then[key] != answer.get(key)}


def check(
    name: str = PLAN["series"],
    wanted: Sequence[str] = (),
    places: Places = USUAL,
    at_once: int = 1,
    record: bool = False,
    keep: pathlib.Path | None = None,
    fetch: bool = True,
    say: Callable[[str], None] = print,
) -> dict:
    """Judge every attempt on record afresh, from its packed file and in an empty folder.

    What has to be there is settled first: the comparisons that were asked for, and the attempts that were published or
    started. Only then is the ledger read. The answer says for each attempt what became of it, for each comparison which
    attempts have shown how a run of it ended, and what is not as it should be.
    """
    past = history.gather(name, places)
    asked = list(wanted) or past.requested
    mine = [entry for entry in past.entries.values() if entry.comparison in asked or entry.comparison not in series.entries(past.frozen)]
    known = sorted(entry.attempt for entry in mine if entry.published or entry.launch)
    published = f"published in commit {past.inventory['ledger']['commit']}" if past.inventory else "not published yet"
    say(f"candidate: the series {name}, {published}: {len(asked)} comparisons asked for, {len(known)} attempts known")
    for path in (series.path_of(name), places.inventory(name), places.ledger(name)):
        if path.is_file():
            say(f"  {sha256(path.read_bytes())}  {path.relative_to(places.clone) if path.is_relative_to(places.clone) else path}")
    ran, checks = past.frozen["tool"]["source sha256"], series.source_digest()
    say(f"  run by the tool with the source {ran[:12]}, checked by the one with {checks[:12]} and the rules {judge.policy()[:12]}")
    problems = [*past.problems, *(problem for entry in mine for problem in entry.problems)]
    if past.apart:
        problems.append(_apart(name, past))
    if not asked:
        problems.append(f"nobody asked for any comparison of the series {name}, so there is nothing to confirm")
    if past.ledger is None and not past.problems:
        problems.append(f"the series {name} has no ledger. `candidate.py collect` writes one")
    problems += [f"{one} has no attempt in the series {name}" for one in asked if not past.of(one)]
    if fetch:
        problems += history.fetch(past, places, only=[entry.attempt for entry in mine])
    today: dict[str, Seen] = {}
    unavailable, rejected = [], []
    with tempfile.TemporaryDirectory() as scratch, concurrent.futures.ThreadPoolExecutor(at_once) as crew:
        work = {}
        for entry in mine:
            row = entry.row
            if row is None:
                if not entry.problems:
                    where = "is on this machine, and not in the ledger yet" if entry.folder else "was started, and there is no evidence of it here"
                    problems.append(f"{entry.attempt} {where}")
                today[entry.attempt] = Seen({"state": MISSING, "reason": "it is not in the ledger"})
            elif row["state"] == LOST:
                today[entry.attempt] = Seen({"state": LOST, "reason": row["reason"]})
                say(f"  {entry.attempt}: {LOST}: {row['reason']}")
            else:
                try:
                    data = history.packed(entry, past.inventory, places)
                    folder = history.unpack(data, entry.attempt, pathlib.Path(scratch) / entry.attempt)
                except HistoryError as problem:
                    problems.append(str(problem))
                    (unavailable if isinstance(problem, Missing) else rejected).append(entry.attempt)
                    state = UNAVAILABLE if isinstance(problem, Missing) else INVALID
                    today[entry.attempt] = Seen({"state": state, "reason": str(problem), **_reported(entry)})
                    continue
                work[crew.submit(_afresh, entry, folder, past.frozen, keep)] = entry, _identity(entry, data, past.frozen)
        for future in concurrent.futures.as_completed(work):
            (entry, key), seen = work[future], future.result()
            today[entry.attempt] = _SEEN[key] = seen
            answer = seen.answer
            say(f"  {entry.attempt}: {answer['state']}{', ' + answer['verdict'] if 'verdict' in answer else ': ' + answer['reason']}")
            if objection := _against(entry, answer):
                problems.append(objection)
                rejected.append(entry.attempt)
            problems += seen.apart
    results = {one: seen.found for one, seen in today.items() if seen.found}
    earlier = record_of(name, past.frozen, places)
    disputed = [*earlier.problems, *(line for lines in _disputed(earlier, past, today).values() for line in lines)]
    problems += disputed
    answers = {e.attempt: _with_the_past(today[e.attempt].answer, e, earlier) for e in mine}
    decisions = {one: decision(one, past.frozen, [(e.attempt, e.budget, answers[e.attempt]) for e in mine if e.comparison == one]) for one in asked}
    problems += [f"{one} is open, because {row['why']}" for one, row in decisions.items() if row["why"].startswith((CONTRARY, FALSE_VERDICT))]
    outcomes = {one: sorted(e.attempt for e in mine if e.comparison == one and _shows_an_outcome(today[e.attempt])) for one in asked}
    uncovered = {one: {e.attempt: _why(today[e.attempt].answer) for e in mine if e.comparison == one} for one, shown in outcomes.items() if not shown}
    problems += [_nothing_to_show(name, one, attempts) for one, attempts in uncovered.items() if attempts]
    done = {
        "series": name,
        "requested": asked,
        "expected": known,
        "checked": sorted(results),
        "rejected": sorted(rejected),
        "unavailable": sorted(unavailable),
        "never published": sorted(entry.attempt for entry in mine if entry.published is None),
        "outcomes": outcomes,
        "without an outcome": uncovered,
        "answers": dict(sorted((one, seen.answer) for one, seen in today.items())),
        "decisions": decisions,
        "problems": list(dict.fromkeys(problems)),
    }
    if record:
        head, path, more = _head(name, past.frozen), earlier.path, {}
        if disputed:
            # The record that said something else stays as it is, for whoever wants to find out how that came about.
            files = _validation_files(name, places)
            next_number = max((_validation_number(one, files[0].stem) or 1 for one in files), default=1) + 1
            path = earlier.path.with_name(f"{files[0].stem}.{next_number}.json")
            more = {"corrects": {"file": earlier.path.name, "sha256": sha256(earlier.path.read_bytes()), "because": disputed}}
        elif earlier.table and "corrects" in earlier.table:
            more = {"corrects": earlier.table["corrects"]}
        # What this check did not look at stays as an earlier one by the same rules has found it.
        rest = {one: row for one, row in earlier.rows.items() if one in past.entries and one not in today}
        history.put(
            path,
            _text(
                {
                    **head,
                    **more,
                    "requested": asked,
                    **{key: done[key] for key in ("expected", "checked", "rejected", "unavailable", "never published", "without an outcome", "problems")},
                    "attempts": dict(sorted({**rest, **{one: _signed(found, head) for one, found in results.items()}}.items())),
                }
            ),
        )
        done["recorded in"] = f"validated/{path.name}"
        if disputed:
            say(f"  validated/{earlier.path.name} stays as it is, and what this check has found is in validated/{path.name}")
    return done


#: How a run can have ended so that its complete record shows it. A run that did not get as far as the tool is not one of them.
ENDED = (FINISHED, judge.TIMED_OUT, judge.OUT_OF_MEMORY, CRASHED)


def _shows_an_outcome(seen: Seen) -> bool:
    """Whether a check has just now seen from complete evidence how a run ended, be it with a proof, a difference or no answer.

    A launch, a row in a ledger, a lost run and an old check show nothing of the kind.
    """
    return seen.whole and seen.answer["state"] in ENDED


def _why(answer: Mapping) -> str:
    return f"{answer['state']}: {answer['reason']}"


def _nothing_to_show(name: str, comparison: str, attempts: Mapping[str, str]) -> str:
    """The gap that a requested comparison leaves in a check."""
    which = "; ".join(f"{one} is {why}" for one, why in attempts.items())
    return f"the series {name} has no outcome of {comparison} that this check could look at. {which}"


def _afresh(entry: Entry, folder: pathlib.Path, frozen: Mapping, keep: pathlib.Path | None) -> Seen:
    """One attempt from its packed file, judged where nobody has checked anything before."""
    work, row = folder.parents[1], entry.row or {}
    whole = (folder / judge.SEAL).is_file()
    answer = judge.judge(folder, frozen, solver_here, work / "checks", fresh=True)
    check = work / "checks" / entry.attempt / answer["check"] if "check" in answer else None
    found = _found(folder, row, answer, check)
    if other := changes(row, answer):
        found[OTHER] = other
    if keep and check:
        shutil.copytree(check, keep / entry.attempt, dirs_exist_ok=True)
    said = _said_by(folder)
    apart = [f"the ledger has another {key!r} for {entry.attempt} than its packed file" for key in said if key in row and row[key] != said[key]]
    asked = series.entries(frozen).get(entry.comparison)
    if asked and judge.CLAIM in answer and not judge.barred(asked) and (less := judge.short(answer, asked)):
        path = asked["case file"]["path"]
        apart.append(f"transfer.json says that {path} asks for all that the authors claim. {entry.attempt} shows that it does not: {less}")
    shutil.rmtree(work)
    return Seen({key: value for key, value in answer.items() if key != "check"}, found, whole, tuple(apart), said)


def _disputed(record: Record, past: History, today: Mapping[str, Seen]) -> dict[str, list[str]]:
    """Where the record of an earlier check by the same rules says something else than this process has found, by attempt.

    That record can be wrong about the verdict, a claim or a number. Whatever it is, the attempt and the place are named.
    """
    path, found = f"validated/{record.path.name}", {}
    for one, said in record.rows.items():
        if one not in past.entries:
            found[one] = [f"{path} speaks of {one}, and nobody knows such an attempt"]
            continue
        seen, pack = today.get(one), (past.entries[one].row or {}).get("pack") or {}
        if seen is None or seen.answer["state"] == MISSING:
            continue
        if not seen.found and pack and said["pack sha256"] != pack["sha256"]:
            found[one] = [f"{path} is about another packed file of {one}"]
        elif (then := _gist(said["answer"])) != (now := _gist(seen.answer)):
            found[one] = [f"{path} says that {one} is {then}, and now it is {now}"]
        elif seen.found:
            # Who checked it and when, and what the ledger said, are no findings about the attempt.
            old, new = ({key: row[key] for key in row if key not in ("checked", "checker", OTHER)} for row in (said, json.loads(_text(seen.found))))
            places = [f"{where} was {then}, and now it is {now}" for where, then, now in _apart_in(old, new)]
            if places:
                found[one] = [f"{path} has something else about {one} than this check. {where}" for where in places[:5]]
    # Only ``check`` writes this list. ``collect`` records the checks of the runs that it takes in.
    for one in (record.table or {}).get("checked", ()):
        if one not in record.rows:
            found[one] = [f"{path} says that {one} was checked, and not what came out"]
    return found


def _apart_in(then: Mapping, now: Mapping) -> Iterator[tuple[str, str, str]]:
    """The places in which two records of a check are not the same, with what each of them has there."""
    for key in dict.fromkeys([*now, *then]):
        a, b = then.get(key), now.get(key)
        if isinstance(a, Mapping) and isinstance(b, Mapping):
            yield from ((f"{key} / {where}", was, is_) for where, was, is_ in _apart_in(a, b))
        elif a != b:
            yield key, *(json.dumps(value)[:200] if value is not None else "not there" for value in (a, b))


def _gist(said: Mapping) -> str:
    return " ".join(filter(None, (said["state"], said.get("verdict"))))


def _against(entry: Entry, answer: Mapping) -> str:
    """What keeps today's judgement from bearing out what is on record, or nothing."""
    row = entry.row or {}
    if answer["state"] in (INVALID, UNCHECKED):
        return f"{entry.attempt} does not show what is on record. {answer['state']}: {answer['reason']}"
    return f"{entry.attempt} is on record as {_gist(row)}, and now it is {_gist(answer)}" if _gist(answer) != _gist(row) else ""


# ---------------------------------------------------------- the command line


#: The groups of comparisons that the command line knows by an option of their own.
WHOLE = ("public", "paper", "further")


def _named(options: argparse.Namespace, requested: Sequence[str] = ()) -> list[str]:
    """The comparisons that the command line speaks of. None of them means the ones that the series asks for."""
    if groups := [name for name in WHOLE if getattr(options, name)]:
        return series.members(groups)
    return list(requested) if options.requested else [known(name, options.variant) for name in options.names]


def _say(line: str) -> None:
    print(line, flush=True)


def _show(options: argparse.Namespace, names: Sequence[str]) -> dict[str, dict]:
    """Print every attempt with the reason why it does not count, if it does not."""
    found = standing(options.series, only=names or None)
    for problem in found["problems"]:
        _say(f"candidate: {problem}")
    for one, decided_ in found["decisions"].items():
        rows = [row for row in found["attempts"] if row["comparison"] == one]
        for row in rows:
            why = decided_["excluded"].get(row["attempt"])
            _say(f"{row['attempt']:48} {'counts: ' + row['verdict'] if not why else 'does not count. ' + why}")
        if decided_["counts"] is None and rows:
            _say(f"  {one} is open: {decided_['why']}")
    return found["decisions"]


def _check(options: argparse.Namespace) -> int:
    if not options.every:
        return _check_one(options, options.series)
    names = list(dict.fromkeys([*history.names(), options.series]))
    failed = [name for name in names if _check_one(options, name)]
    _say(f"candidate: {len(names) - len(failed)} of {len(names)} series are as they were published{', but not ' + ', '.join(failed) if failed else ''}")
    return 1 if failed else 0


def _check_one(options: argparse.Namespace, name: str) -> int:
    keep = options.keep / name if options.keep and options.every else options.keep
    found = check(name, _named(options), at_once=options.at_once, record=options.record, keep=keep, fetch=not options.no_fetch, say=_say)
    for problem in found["problems"]:
        _say(f"candidate: {problem}")
    answers = found["answers"].values()
    proofs, differences = (sum(a.get("verdict") == verdict and a["state"] == FINISHED for a in answers) for verdict in (EQUIVALENT, DIFFERENT))
    settled = sum(row["counts"] is not None for row in found["decisions"].values())
    others = len(found["checked"]) - proofs - differences - len(set(found["rejected"]) & set(found["checked"]))
    _say(
        f"candidate: {len(found['checked'])} of {len(found['expected'])} attempts of the series {name} were judged afresh: "
        f"{proofs} proofs, {differences} differences, {max(0, others)} without an answer, {len(found['rejected'])} rejected"
    )
    covered = sum(bool(attempts) for attempts in found["outcomes"].values())
    _say(f"candidate: of {len(found['requested'])} comparisons that were asked for, {covered} have an outcome that was checked just now")
    _say(f"candidate: {settled} of {len(found['requested'])} comparisons are settled, and there are {len(found['problems'])} problems")
    return 1 if found["problems"] else 0


def _collect(options: argparse.Namespace) -> int:
    done = collect(options.series, packs=options.packs, lost=options.lost)
    rows = done["ledger"]["attempts"]
    _say(f"candidate: the ledger of the series {options.series} has {len(rows)} attempts, and {len(done['new'])} of them are new")
    for one in done["open"]:
        _say(f"candidate: {one} was started, and there is no evidence of it here. If none is left anywhere, say collect --lost {one}")
    found = standing(options.series)
    settled = [one for one, row in found["decisions"].items() if row["counts"]]
    _say(f"candidate: {len(settled)} of {len(found['requested'])} comparisons that were asked for are settled")
    return 1 if done["open"] else 0


def _run(options: argparse.Namespace) -> int:
    frozen = chosen(options.series)
    names = _named(options, frozen["requested"])
    if options.series != TRIAL and not options.dry_run and changed():
        raise series.SeriesError(f"this checkout has changes that are in no commit, so no attempt would count. Commit them first, or say --series {TRIAL}")
    if options.pending:
        past = history.gather(options.series)
        for problem in [] if options.no_fetch else history.fetch(past, only=[entry.attempt for name in names for entry in past.of(name)]):
            _say(f"candidate: {problem}")
        # Nothing is left out because of a saved answer. The evidence is judged again, which takes a few seconds for each run.
        before = decided(names, frozen)
        for problem in dict.fromkeys(line for one in names for line in before[one].get("disputed", ())):
            _say(f"candidate: {problem}")
        for one in names:
            if before[one]["counts"]:
                _say(f"candidate: {one} is settled by {before[one]['counts']}")
        names = [one for one in names if not before[one]["counts"]]
    if options.dry_run:
        for one in names:
            _say(f"candidate: {one} would run")
        return 0
    if options.series == TRIAL:
        _say(f"candidate: this belongs to the series {TRIAL} and never counts")
    for one in names:
        run(one, frozen, say=_say)
    found = decided(names, frozen)
    good = [one for one in names if found[one]["counts"]]
    if len(names) != 1:
        _say(f"candidate: {len(good)} of {len(names)} as expected")
    for one in names:
        if one not in good:
            _say(f"candidate: {one} is open: {found[one]['why']}")
    return 0 if len(good) == len(names) else 1


def _fetch(options: argparse.Namespace) -> int:
    names = [options.named] if options.named else history.names()
    problems = [problem for name in names for problem in history.fetch(history.gather(name))]
    for problem in problems:
        _say(f"candidate: {problem}")
    if not problems:
        _say(f"candidate: every packed file of the series {', '.join(names)} is here")
    return 1 if problems else 0


def _publish(options: argparse.Namespace) -> int:
    asked = series.members(options.asked_for)
    found = history.publish(options.series, options.ledger_at, options.packs_at, options.packs_in, options.branch, asked)
    _say(f"candidate: the inventory of the series {options.series} has {len(found['attempts'])} attempts of {len(found['requested'])} comparisons")
    return 0


def main() -> int:
    global AT_ONCE
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("run", "show", "collect", "check", "fetch", "publish"))
    parser.add_argument("names", nargs="*", metavar="CASE")
    parser.add_argument("--variant", help="replace a program, or compare more, as contracts.toml says")
    parser.add_argument("--public", action="store_true", help="the twenty comparisons that anybody can try")
    parser.add_argument("--paper", action="store_true", help="all 59 comparisons")
    parser.add_argument("--further", action="store_true", help="the cases of further.toml, which are not among the 59")
    parser.add_argument("--requested", action="store_true", help="all that the series asks for")
    parser.add_argument("--series", help="a frozen series, or 'trial'. Without it, the one that the plan names")
    parser.add_argument("--pending", action="store_true", help="run: leave out the comparisons that this series has settled")
    parser.add_argument("--dry-run", action="store_true", help="run: only say which comparisons would run")
    parser.add_argument("--packs", type=pathlib.Path, help="collect: where the packed attempts go")
    parser.add_argument("--lost", action="append", default=[], metavar="ATTEMPT", help="collect: nothing is left of this attempt")
    parser.add_argument("--record", action="store_true", help="check: write down what came out")
    parser.add_argument("--keep", type=pathlib.Path, help="check: keep the reports and logs of all checks in this folder")
    parser.add_argument("--at-once", type=int, default=AT_ONCE, metavar="N", help="show, run --pending, collect, check: judge this many attempts at a time")
    parser.add_argument("--no-fetch", action="store_true", help="check, run --pending: use only the packed files that are here")
    parser.add_argument("--every", action="store_true", help="check: every series that has any run on record, and the current one")
    parser.add_argument("--ledger-at", metavar="COMMIT", help="publish: the commit that has the ledger")
    parser.add_argument("--packs-at", metavar="COMMIT", help="publish: the commit that has the packed files")
    parser.add_argument("--packs-in", default="parity/attempts/candidate", metavar="FOLDER", help="publish: where they are in that commit")
    parser.add_argument("--branch", help="publish: a branch to fetch that commit from")
    parser.add_argument("--asked-for", nargs="+", default=[], metavar="CASE", help="publish: the scope of a series whose record does not say it")
    options = parser.parse_intermixed_args()  # Python 3.12 takes no name after an option otherwise.
    options.named, options.series = options.series, options.series or PLAN["series"]
    AT_ONCE = options.at_once
    if options.variant and len(options.names) != 1:
        parser.error("--variant goes with one case")
    if options.action == "run" and sum(getattr(options, name) for name in WHOLE) + options.requested + bool(options.names) != 1:
        parser.error("name some cases, or say --requested, --public, --paper or --further")
    if options.action == "publish" and not (options.ledger_at and options.packs_at):
        parser.error("publish needs --ledger-at and --packs-at")
    if options.every and _named(options):
        parser.error("--every checks what each series asks for, so it goes with no case")
    try:
        if options.action == "show":
            _show(options, _named(options))
            return 0
        return {"run": _run, "collect": _collect, "check": _check, "fetch": _fetch, "publish": _publish}[options.action](options)
    except (contracts.ContractError, series.SeriesError, HistoryError) as problem:
        print(f"candidate: {problem}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
