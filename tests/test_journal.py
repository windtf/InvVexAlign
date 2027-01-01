"""A run that is stopped can go on, and nobody has to trust what it left behind."""

import json
import pathlib
import signal
import stat
import subprocess
import sys
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest

from invexalign import case, cli, journal
from invexalign.aliasing import PLAINLY_MS
from invexalign.journal import Journal, JournalError
from invexalign.outcome import EQUIVALENT, UNDECIDED, Checked
from invexalign.recheck import recheck
from invexalign.rules import Obligation
from invexalign.run import run
from invexalign.smtlib import Assertion
from invexalign.solver import SAT, UNKNOWN, UNSAT, Answer, Budget, Solver
from invexalign.terms import FALSE
from invexalign.verify import ask_again

ROOT = pathlib.Path(__file__).parents[1]
BITFLIP, EVEN_ONLY = ROOT / "cases" / "bitflip-x86.toml", ROOT / "cases" / "even-only.toml"
ABOUT = {"case": "a", "tool": {"version": "1"}}


def counting(tmp_path, says):
    """A solver that gives one answer to everything, and a file with a line for every time it was asked."""
    path, log = tmp_path / "solver", tmp_path / "asked"
    path.write_text(f"#!/bin/sh\necho >> {log}\n{says}\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return Solver("fake", str(path), "0"), lambda: len(log.read_text()) if log.exists() else 0


def reopened(path, about=ABOUT):
    again = Journal()
    again.keep(path, about)
    return again


# ----------------------------------------------------------- one question twice


def test_the_search_asks_a_question_once_and_a_proof_asks_it_again(tmp_path):
    solver, asked = counting(tmp_path, "echo unsat")
    solver.journal = Journal()
    for _ in range(3):
        assert solver.run_text("q", Budget()).status == UNSAT
    assert (asked(), solver.journal.repeated) == (1, 2)
    for number in (2, 3):  # not even for a proof before
        assert solver.run_text("q", Budget(), proof=True).status == UNSAT
        assert asked() == number


@pytest.mark.parametrize("change", ["text", "time", "memory", "solver", "options"])
def test_an_answer_is_for_one_question_one_solver_and_one_budget(tmp_path, change):
    solver, asked = counting(tmp_path, "echo unsat")
    solver.journal = Journal()
    solver.run_text("q", Budget())
    text, budget = "q", Budget()
    match change:
        case "text":
            text = "q "
        case "time":
            budget = Budget(timeout_ms=1)
        case "memory":
            budget = Budget(memory_mb=1)
        case "solver":
            solver.version = "1"
        case "options":
            solver.options = ("--fast",)
    solver.run_text(text, budget)
    assert asked() == 2


def test_a_question_without_an_answer_is_asked_again(tmp_path):
    solver, asked = counting(tmp_path, "echo unknown")
    solver.journal = Journal()
    solver.journal.keep(tmp_path / "journal", ABOUT)
    assert [solver.run_text("q", Budget()).status for _ in range(2)] == [UNKNOWN] * 2
    solver.journal.close(UNDECIDED)
    solver.journal = reopened(tmp_path / "journal")
    assert solver.run_text("q", Budget()).status == UNKNOWN
    assert (asked(), solver.journal.taken_over, solver.journal.earlier[0].answers) == (3, 0, 0)


# -------------------------------------------------------------------- the file


def test_a_later_run_takes_over_the_answers_with_their_values_and_says_where_they_come_from(tmp_path):
    first, path = Journal(), tmp_path / "journal"
    first.keep(path, ABOUT)
    assert first.recall("a", proof=True) is None and first.recall("b", proof=False) is None and first.recall("c", proof=False) is None
    first.note("a", Answer(UNSAT, 1.5))
    first.note("b", Answer(SAT, 0.25, values=(2**64 - 1, True)))
    first._file.close()  # as if it had been stopped here
    second = reopened(path)
    assert [run.to_json() for run in second.earlier] == [{"run": first.name, "answers": 2, "stopped with questions on their way": 1}]
    assert second.recall("a", proof=True) == Answer(UNSAT, 1.5, run=first.name)
    assert second.recall("b", proof=False) == Answer(SAT, 0.25, values=(2**64 - 1, True), run=first.name)
    assert second.recall("c", proof=False) is None
    second.note("c", Answer(UNSAT, 0.5))
    second.close(EQUIVALENT)
    third = reopened(path)
    assert [run.verdict for run in third.earlier] == ["", EQUIVALENT]
    assert third.recall("c", proof=True).run == second.name and third.recall("a", proof=True).run == first.name


@pytest.mark.parametrize(
    "rest",
    [
        '{"answered": "b", "status": "uns',
        '{"answered": "b", "status": "unsat", "seconds": 1}',
        "\0\0\0\0\n",
        "[]\n",
        '{"answered": "b", "status": "sat", "seconds": 1, "values": 7}\n',
        '{"answered": "b", "status": "sat", "seconds": 1, "values": ["7"]}\n',
        '{"answered": "b", "status": "unsat", "seconds": 1, "detail": ["fast"]}\n',
    ],
)
def test_a_line_that_was_not_finished_is_dropped(tmp_path, rest):
    first, path = Journal(), tmp_path / "journal"
    first.keep(path, ABOUT)
    first.note("a", Answer(UNSAT, 1))
    first._file.close()
    whole = path.read_bytes()
    path.write_bytes(whole + rest.encode())
    second = reopened(path)
    assert second.at_hand == 1 and second.recall("b", proof=True) is None
    second._file.close()
    assert path.read_bytes().startswith(whole + b'{"run"')


def test_another_program_contract_tool_or_solver_needs_another_journal(tmp_path):
    path = tmp_path / "journal"
    reopened(path).close(UNDECIDED)
    before = path.read_bytes()
    with pytest.raises(JournalError, match="belongs to another run: the case is not the same"):
        reopened(path, {**ABOUT, "case": "b"})
    with pytest.raises(JournalError, match="the case, the tool and the solver are not the same"):
        reopened(path, {"case": "b", "tool": {"version": "2"}, "solver": "z"})
    assert path.read_bytes() == before


@pytest.mark.parametrize("text", ["my notes\n", '{"journal": 1}\n', '{"journal": 0, "about": {}}\n'])
def test_another_file_is_left_alone(tmp_path, text):
    path = tmp_path / "notes"
    path.write_text(text)
    with pytest.raises(JournalError, match="is not a journal"):
        reopened(path)
    assert path.read_text() == text


def test_two_runs_cannot_write_to_one_journal(tmp_path):
    first = reopened(tmp_path / "journal")
    with pytest.raises(JournalError, match="another run is writing"):
        reopened(tmp_path / "journal")
    first.close(EQUIVALENT)
    assert reopened(tmp_path / "journal").earlier[0].verdict == EQUIVALENT


def test_the_source_digest_changes_with_any_file_of_the_package(tmp_path, monkeypatch):
    package = tmp_path / "invexalign"
    package.mkdir()
    (package / "journal.py").write_text("one")
    monkeypatch.setattr(journal, "__file__", str(package / "journal.py"))
    digests = []
    for name, text in (("journal.py", "one"), ("journal.py", "two"), ("other.py", "")):
        (package / name).write_text(text)
        journal.source_digest.cache_clear()
        digests.append(journal.source_digest())
    journal.source_digest.cache_clear()
    assert len(set(digests)) == 3


# ------------------------------------------------------------ whole runs


def obligations(folder):
    """What a bundle lists as proved, and the digest of each question that was asked as it is.

    A question without a quick answer is asked in two parts. Whether an answer is quick depends on what else the machine does, so
    the parts do not count here.
    """
    index = {e["id"]: e for e in json.loads((folder / "obligations" / "index.json").read_text())["obligations"]}
    whole = {name: e for name, e in index.items() if not name.endswith("-layout")}
    said = {name: [e[key] for key in ("kind", "purpose", "about", "expected", "actual")] for name, e in whole.items()}
    return said, {name: e["sha256"] for name, e in whole.items() if f"{name}-layout" not in index}


#: The search gives some questions only a short time: half a second to one that would make the proof shorter, and two seconds to one about
#: many facts at once. On a busy machine that can run out, and then the proof uses other facts of the same set. These runs wait longer.
PATIENT = "from invexalign import cli, refine; refine.READABILITY_MS = refine.TOGETHER_MS = 20_000; raise SystemExit(cli.main())"


def verify(case_file, folder, *more):
    return [sys.executable, "-c", PATIENT, "verify", str(case_file), "--out", str(folder), "--jobs", "3", *map(str, more)]


@pytest.fixture(scope="module")
def cold(tmp_path_factory):
    """The evidence of a run that nobody disturbed."""
    folder = tmp_path_factory.mktemp("cold") / "bundle"
    subprocess.run(verify(BITFLIP, folder), check=True, capture_output=True)
    return folder


def asked_again(path):
    """What the last run in a journal asked although the file had the answer, and all that the file had. A busy machine changes neither meaning."""
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    start = max(number for number, line in enumerate(lines) if "run" in line)
    known = {line["answered"] for line in lines[:start] if line.get("status") in ("sat", "unsat")}
    return {line[word] for line in lines[start:] for word in ("asked", "answered") if line.get(word) in known}, known


def test_a_run_that_is_killed_goes_on_and_comes_to_the_same_proof(cold, bitwuzla, tmp_path):
    path, folder = tmp_path / "journal", tmp_path / "bundle"
    with subprocess.Popen(verify(BITFLIP, folder, "--journal", path), stderr=subprocess.DEVNULL) as first:
        while first.poll() is None and (not path.exists() or path.read_bytes().count(b'"answered"') < 180):
            time.sleep(0.02)
        first.send_signal(signal.SIGKILL)
    assert first.returncode == -signal.SIGKILL and not folder.exists()  # it was at work and has left no result

    second = subprocess.run(verify(BITFLIP, folder, "--journal", path), check=True, capture_output=True, text=True)
    assert "going on from 1 earlier run, with " in second.stderr
    result, calls = (json.loads((f / "result.json").read_text()) for f in (folder, cold))
    (proved, texts), (expected, others) = obligations(folder), obligations(cold)
    assert proved == expected
    both = texts.keys() & others.keys()
    assert len(both) > len(proved) / 2 and all(texts[name] == others[name] for name in both)
    for file in ("invariants.json", "functions/left.json", "functions/right.json"):
        assert (folder / file).read_bytes() == (cold / file).read_bytes()
    assert (result["verdict"], result["claims"]) == (calls["verdict"], calls["claims"])

    # It says what it took over, from which run, and what was on its way when that one was stopped.
    (earlier,) = result["earlier runs"]
    taken = result["counters"]["answers from earlier runs"]
    # Some answers can be left over: a question in two parts is not needed if it has a quick answer this time.
    assert 50 < taken <= earlier["answers"] and 0 <= earlier["stopped with questions on their way"] <= 3
    index = json.loads((folder / "obligations" / "index.json").read_text())["obligations"]
    # Only the questions of the proof are asked again, and only those that the earlier run had come to.
    repeated, known = asked_again(path)
    assert len(repeated) <= len(index) <= result["counters"]["solver calls"] and len(known) == earlier["answers"]
    # A recheck has no journal. It asks for everything again.
    report = recheck(folder, bitwuzla, jobs=3)
    assert report.accepted and report.discharged == report.queries == len(index)


def test_a_run_does_not_take_a_proof_from_a_journal(bitwuzla, tmp_path):
    """The file has an answer to every question. The search needs no other. The solver still has to say all that the proof rests on."""
    path, problem = tmp_path / "journal", case.load(BITFLIP)
    first = run(problem, bitwuzla, jobs=3, journal=path)
    again = run(problem, bitwuzla, jobs=3, journal=path)
    assert first.verdict == again.verdict == EQUIVALENT
    proof = [*again.preliminary, *again.attempt.checked]
    assert len(proof) > 50 and not [c.obligation.id for c in proof if c.answer.run or not c.holds]
    # Whatever the second run asks although the file has the answer is a question of the proof.
    repeated, known = asked_again(path)
    assert len(repeated) <= len(proof) <= again.settings.solver.calls < first.settings.solver.calls and len(known) > 2 * len(proof)


def even_only(folder, old="", new=""):
    """A copy of the case that is only tried on even lengths and never learns that there are others."""
    text = EVEN_ONLY.read_text().replace('binary = "', f'binary = "{EVEN_ONLY.parent}/')
    path = folder / "even-only.toml"
    path.write_text(text.replace(old, new) if old else text)
    return path


def falsified(path, solver, budget, checked):
    """Turn the answers to some questions into the ones that a proof needs, wherever the journal has them."""
    names = {solver.name_of(c.text, b, proof=True): c.obligation.expect for c in checked for b in (budget, replace(budget, timeout_ms=PLAINLY_MS))}
    lines = [json.loads(line) for line in path.read_bytes().splitlines()]
    changed = [entry.update(status=names[entry["answered"]], values=[]) for entry in lines if entry.get("answered") in names]
    path.write_text("".join(json.dumps(entry) + "\n" for entry in lines))
    return len(changed)


@pytest.mark.parametrize("blind", ["10, 34", "10, 11"])
def test_answers_that_somebody_has_changed_are_found_out(bitwuzla, tmp_path, blind):
    """The proof lacks the odd lengths. With other answers in the journal, the next run believes that there are none, whatever the blind runs could show."""
    path = tmp_path / "journal"
    problem = case.load(even_only(tmp_path, "[tests]\n", f"[tests]\nblind = [{blind}]\n"))
    outcome = run(problem, bitwuzla, jobs=3, steps=1, journal=path)
    assert outcome.verdict == UNDECIDED
    failed = [c for c in outcome.attempt.checked if not c.holds]
    assert falsified(path, outcome.settings.solver, outcome.attempt.budget, failed) >= len(failed) >= 1
    with pytest.raises(JournalError, match=r"the journal has unsat as the answer to coverage-.*, and now bitwuzla says sat"):
        run(problem, bitwuzla, jobs=3, steps=1, journal=path)


def test_a_contract_that_allows_nothing_stays_one_whatever_the_journal_says(bitwuzla, tmp_path):
    path = tmp_path / "journal"
    problem = case.load(even_only(tmp_path, "[tests]\n", '[contract.assume]\n"never" = "false"\n\n[tests]\n'))
    outcome = run(problem, bitwuzla, jobs=3, journal=path)
    failed = [c for c in outcome.preliminary if not c.holds]
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "contract") and failed
    assert falsified(path, outcome.settings.solver, outcome.settings.budget, failed) >= 1
    with pytest.raises(JournalError, match="the journal has sat as the answer to entry"):
        run(problem, bitwuzla, jobs=3, journal=path)


@pytest.mark.parametrize("place", ["answer", "second"])
@pytest.mark.parametrize("says", [UNSAT, UNKNOWN, SAT])
def test_a_question_that_an_earlier_run_has_answered_is_asked_again(tmp_path, says, place):
    """One answer comes from a file, and one from this run. Only the first is asked for again, and what comes out counts."""
    solver, asked = counting(tmp_path, f"echo {says}")
    settings = SimpleNamespace(jobs=1, budget=Budget(), solver=solver, second=solver if place == "second" else None)
    about = Obligation("frame-1", "frame", "nothing else changes", (), (), Assertion(FALSE, "goal"))
    old, new = (Checked(about, "q", Answer(UNSAT, 1.0), Answer(UNSAT, 1.0) if place == "second" else None) for _ in range(2))
    setattr(old, place, Answer(UNSAT, 1.0, run="yesterday"))
    if says == SAT:
        with pytest.raises(JournalError, match="has unsat as the answer to frame-1, from the run yesterday, and now fake says sat"):
            ask_again([old, new], settings)
        return
    ask_again([old, new], settings)
    assert (asked(), getattr(old, place).status, getattr(old, place).run, new.holds) == (1, says, "", True)


def test_a_journal_of_another_case_or_with_other_limits_is_refused(capsys, tmp_path):
    path, short = tmp_path / "journal", even_only(tmp_path)
    options = ["--quiet", "--jobs", "3", "--steps", "1", "--journal", str(path), "--out", str(tmp_path / "bundle")]
    assert cli.main(["verify", str(short), *options]) == 2
    before = path.read_bytes()
    assert cli.main(["verify", str(short), *options, "--timeout", "7"]) == 3
    assert "belongs to another run: the limits are not the same" in capsys.readouterr().err
    even_only(tmp_path, "[search]", "[search]\nedges = 61")
    assert cli.main(["verify", str(short), *options]) == 3
    assert "belongs to another run: the case and the limits are not the same" in capsys.readouterr().err
    assert path.read_bytes() == before
