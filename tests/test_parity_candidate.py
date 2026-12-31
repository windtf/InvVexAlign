"""What an attempt shows is worked out from its files and from a fresh check, and never from what it says (4.1, 9.1, 12).

Two attempts are real, one for each definite verdict. The others are copies of these with something
wrong. test_parity_forged.py has the ones where everything else was made to fit.
"""

import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys

import candidate
import contracts
import history
import judge
import pytest
import series
import transfer
import watching
from building import ROOT, X86, described
from candidate import Places

from invexalign import bundle
from invexalign.case import from_mapping
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED

PROVED, REFUTED = "sum1d-gcc", "s000-gcc-wrong-lane"
FROZEN, NAMED = series.now(series.TRIAL), series.now("one")
ALONE, PROGRAMS = judge.CHECKS


def quiet(_):
    pass


@pytest.fixture(scope="module")
def attempts(tmp_path_factory):
    """Two real attempts in a scratch folder, and each has been judged once."""
    work = tmp_path_factory.mktemp("candidate")
    folders = {name: candidate.attempt(name, "standard", FROZEN, Places(work=work), quiet) for name in (PROVED, REFUTED)}
    for folder in folders.values():
        candidate.judged(folder, FROZEN, Places(work=work))
    return folders


@pytest.fixture
def copy(attempts, tmp_path):
    """A copy of an attempt and of its check, which a test may damage."""

    def copied(name):
        work = attempts[name].parents[1]
        for part in ("attempts", "checks"):
            shutil.copytree(work / part / attempts[name].name, tmp_path / part / attempts[name].name)
        return tmp_path / "attempts" / attempts[name].name

    return copied


def judged(folder, frozen=FROZEN, **options):
    return candidate.judged(folder, frozen, Places(work=folder.parents[1]), **options)


def seal(folder):
    (folder / judge.SEAL).unlink()
    judge.write_seal(folder)


def edited(path, change):
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data, indent=1) + "\n")


def reports(attempts, name):
    """What the two checks said about a genuine attempt."""
    (check,) = (attempts[name].parents[1] / "checks" / attempts[name].name).iterdir()
    return json.loads((check / "check.json").read_text())["checks"]


# ------------------------------------------------------------- what is right


@pytest.mark.parametrize(("name", "verdict"), [(PROVED, EQUIVALENT), (REFUTED, DIFFERENT)])
def test_an_attempt_from_the_command_line_to_checked_evidence(attempts, name, verdict):
    folder, found = attempts[name], judged(attempts[name])
    entry, record = FROZEN["comparisons"][name], json.loads((folder / "record.json").read_text())
    assert (found["state"], found["verdict"], found["assistance"]) == (judge.FINISHED, verdict, "automatic")
    assert judge.counts(found, entry) and candidate.over(found, FROZEN) and record["comparison"] == entry
    assert (entry["case"], entry["variant"]) == (contracts.parent(name), "wrong-lane" if name == REFUTED else None)
    assert (entry["profile"], entry["expected"]) == ("historical", verdict)
    assert record["run"]["process"] == record["run"]["command"] and record["tool"] == FROZEN["tool"]
    # Nothing on the command line says which answer is expected.
    assert not any(word in " ".join(record["run"]["command"]) for word in (EQUIVALENT, DIFFERENT, "expect"))


def test_the_checks_are_two_new_processes_and_one_has_no_packages(attempts):
    """Without them there is no emulator, so a difference stays open there and is confirmed by the other check."""
    proof, difference = reports(attempts, PROVED), reports(attempts, REFUTED)
    assert [difference[name]["exit status"] for name in judge.CHECKS] == [judge.STATUS[UNDECIDED], 0]
    assert [proof[name]["lifted again"] for name in judge.CHECKS] == [False, True]
    assert all(proof[name]["queries"] == proof[name]["discharged"] > 50 for name in judge.CHECKS)
    assert {r["side"] for r in difference[PROGRAMS]["replays"] if r["independent"]} == {"left", "right"}


@pytest.mark.parametrize("name", [PROVED, REFUTED])
def test_a_bundle_holds_everything_that_its_answer_rests_on(attempts, name, tmp_path):
    """Far from this repository, the full check still has all that it needs. It reads the programs again, asks every question, and repeats the difference."""
    shutil.copytree(attempts[name] / "bundle", tmp_path / "bundle")
    done, opened = watching.of_the_project(tmp_path, "recheck", "bundle", "--regenerate", "--jobs", "3")
    assert done.returncode == 0, done.stdout + done.stderr
    assert not opened


# --------------------------------------------- files that changed or do not fit


@pytest.mark.parametrize(
    ("damage", "words"),
    [
        (lambda f: (f / "verify.log").write_text((f / "verify.log").read_text() + "\n"), "verify.log was changed after the attempt"),
        (lambda f: (f / "bundle" / "note.txt").write_text("proved"), "does not list exactly the files"),
        (lambda f: (f / "bundle" / "obligations" / "entry-contract.smt2").unlink(), "does not list exactly the files"),
    ],
    ids=["altered", "a file too many", "a file too few"],
)
def test_an_attempt_does_not_change_afterwards(copy, damage, words):
    folder = copy(PROVED)
    assert judged(folder)["state"] == judge.FINISHED
    damage(folder)
    found = judged(folder)
    assert found["state"] == judge.INVALID and words in found["reason"] and "verdict" not in found


def _run(folder, **changes):
    edited(folder / "record.json", lambda record: record["run"].update(changes))


def _record(folder, /, **changes):
    edited(folder / "record.json", lambda record: record.update(changes))


def _result(folder, **changes):
    """The evidence says something else, and its manifest and the record go along."""
    edited(folder / "bundle" / "result.json", lambda result: result.update(changes))
    _refit(folder)


def _refit(folder):
    manifest = folder / "bundle" / "manifest.json"
    files = [p for p in manifest.parent.rglob("*") if p.is_file() and p != manifest]
    edited(manifest, lambda m: m.update(files={p.relative_to(manifest.parent).as_posix(): series.sha256(p.read_bytes()) for p in files}))
    _run(folder, **{"manifest sha256": series.sha256(manifest.read_bytes())})


def _another_case(folder):
    edited(folder / "bundle" / "case.json", lambda case: case.update(search={"predicates": 7}))
    _refit(folder)


def _more_steps(folder):
    edited(folder / "bundle" / "result.json", lambda result: result["search"]["at most"].update(steps=9))
    _refit(folder)


def _more_time(folder):
    """Five times as long is what the second step of the search allows, and seven times is what no step does."""
    edited(folder / "bundle" / "obligations" / "index.json", lambda index: index["budget"].update(timeout_ms=7 * index["budget"]["timeout_ms"]))
    _refit(folder)


def _another_program(folder):
    path = folder / "bundle" / "functions" / "right.bin"
    path.write_bytes(path.read_bytes() + bytes(1))
    _refit(folder)


def _two_entries_with_one_name(folder):
    path = folder / "record.json"
    path.write_text(path.read_text().replace('"budget": "standard"', '"budget": "long",\n "budget": "standard"'))


def _another_name(folder):
    """The proof of one comparison under the name of another."""
    _record(folder, comparison=FROZEN["comparisons"]["s000-gcc"])


#: Files at odds with each other, although the seal fits: how to get there, and what the judge says.
AT_ODDS = {
    "a verdict that the program did not return": (lambda f: _result(f, verdict=DIFFERENT), "does not go with exit status 0"),
    "a verdict that the program did not print": (
        lambda f: (_result(f, verdict=DIFFERENT), _run(f, **{"exit status": 1})),
        "the log does not show the verdict",
    ),
    "an older format of the evidence": (lambda f: _result(f, schema=3), f"the evidence has format 3, and this version of the tool writes {bundle.SCHEMA}"),
    "evidence that somebody replaced": (lambda f: _run(f, **{"manifest sha256": "0" * 64}), "not the one that the run left behind"),
    "other settings of the search": (_another_case, "or about one with other settings: search"),
    "a longer search than planned": (_more_steps, "the search had other limits than the budget"),
    "more time for a question than any step has": (_more_time, "the questions had other limits than any step of the search may have"),
    "another program": (_another_program, "functions/right.bin"),
    "another profile": (lambda f: _result(f, **{"contract profile": "strict"}), "the check without packages says: "),
    "packages of another version": (
        lambda f: _result(f, versions={**json.loads((f / "bundle" / "result.json").read_text())["versions"], "pyvex": "10.0.9"}),
        "other versions of the packages",
    ),
    "a proof of another comparison": (_another_name, "the comparison is not the one that was frozen"),
    "another process": (lambda f: _run(f, process=["echo", "EQUIVALENT: all 62 obligations hold"]), "the process that ran is not the command"),
    "nothing about the process": (lambda f: _run(f, process=[]), "the process that ran is not the command"),
    "another start": (lambda f: _run(f, started="2026-12-01T00:00:00.000+00:00"), "did not start when the name of the attempt says"),
    "more time than allowed": (lambda f: _run(f, **{"wall seconds": 5000.0}), "took longer than its limit allows"),
    "a limit that it did not reach": (
        lambda f: _run(f, **{"stopped at the limit": True, "exit status": -signal.SIGKILL}),
        "the run was not stopped at its limit",
    ),
    "another series": (lambda f: _record(f, series="main"), "the attempt belongs to the series main"),
    "another frozen record": (lambda f: _record(f, **{"frozen sha256": "0" * 64}), "made for another frozen record"),
    "a budget that nobody planned": (lambda f: _record(f, budget="endless"), "there is no budget 'endless'"),
    "one more word": (lambda f: _record(f, eligible=True), "something that does not belong there: eligible"),
    "one word less": (lambda f: edited(f / "record.json", lambda r: r.pop("solver")), "the record does not say: solver"),
    "a word instead of a number": (lambda f: _run(f, **{"exit status": "0"}), "wrong kind of value for exit status"),
    "two entries with one name": (_two_entries_with_one_name, "record.json has two entries called budget"),
}


@pytest.mark.parametrize("name", AT_ODDS)
def test_files_that_do_not_fit_together_show_nothing(copy, name):
    folder = copy(PROVED)
    damage, words = AT_ODDS[name]
    damage(folder)
    seal(folder)
    found = judged(folder)
    assert found["state"] == judge.INVALID and words in found["reason"], found
    assert "verdict" not in found and not judge.counts(found, FROZEN["comparisons"][PROVED])


@pytest.mark.parametrize(
    ("gone", "state", "words"),
    [
        ("bundle/functions/left.json", judge.INVALID, "the check without packages says: cannot read the evidence in bundle: FileNotFoundError: "),
        ("bundle/functions/left.bin", judge.INVALID, "nobody can lift the left binary again: cannot read bundle/functions/left.bin: "),
        ("record.json", judge.INVALID, "No such file or directory: 'record.json'"),
    ],
    ids=["a check rejects it", "the check that lifts again rejects it", "the judge finds it"],
)
def test_a_reason_is_the_same_wherever_the_files_are(attempts, tmp_path, gone, state, words):
    """The record of a check is held against later checks, and each of them unpacks the run in a new place."""
    name, said = attempts[PROVED].name, []
    for place in ("here", "somewhere-else"):
        folder = shutil.copytree(attempts[PROVED], tmp_path / place / "attempts" / name)
        (folder / gone).unlink()
        if gone.startswith("bundle"):
            _refit(folder)
        seal(folder)
        said.append({key: value for key, value in judged(folder).items() if key != "check"})
    assert said[0] == said[1] and said[0]["state"] == state and words in said[0]["reason"], said
    assert not any(str(place) in json.dumps(said) for place in (tmp_path, ROOT)), said


# ------------------------------------------------------ what the checks have to say


def _none(checks, name, **changes):
    checks[name].update(changes)


def _open(checks, name, claim):
    """What the checker reports if one question has the wrong answer, and what it still shows then."""
    found = checks[name]
    kept = [other for other in found["claims"] if claim != "equivalence" and other != claim]
    lacks = {other: ["coverage-start needs unsat and got sat"] if other not in kept else [] for other in found["lacking"]}
    found.update(claims=kept, lacking=lacks, discharged=found["queries"] - 1)


def _fault(doubt, unseen=False):
    """What the checker reports about an input on which a fault stops only one of the two functions."""
    what = "the left function is stopped by SIGFPE at +0x4, and the right one returns"
    return {"what": what, "doubt": doubt, "not run": unseen, "open": [], "replays": []}


#: One thing in the reports of the two checks: how to change it, and the objection.
OBJECTIONS = {
    "a check that rejects": (PROVED, lambda c: _none(c, ALONE, accepted=False, problems=["entry-contract is unknown"]), "says: entry-contract is unknown"),
    "a check with a problem": (PROVED, lambda c: _none(c, PROGRAMS, problems=["something"]), "says: something"),
    "an open question": (
        PROVED,
        lambda c: _open(c, ALONE, "equivalence"),
        "without packages does not show equivalence: coverage-start needs unsat and got sat",
    ),
    "a gap that a claim does not mention": (PROVED, lambda c: c[ALONE]["lacking"].update(equivalence=["a gap"]), "does not show equivalence: a gap"),
    "no question": (PROVED, lambda c: _none(c, PROGRAMS, queries=0, discharged=0), "from the programs asked nothing"),
    "a missing claim": (PROVED, lambda c: _none(c, ALONE, claims=["termination"]), "does not show equivalence: it does not say why"),
    "a check that failed": (PROVED, lambda c: c[ALONE].update({"exit status": 1}), "ended with status 1"),
    "another verdict": (PROVED, lambda c: _none(c, PROGRAMS, verdict=DIFFERENT), "was about another verdict"),
    "other evidence": (PROVED, lambda c: c[PROGRAMS].update({"bundle sha256": "0"}), "was about another bundle sha256"),
    "another case file": (PROVED, lambda c: c[ALONE].update({"case sha256": "0"}), "was about another case sha256"),
    "no case file": (PROVED, lambda c: c[ALONE].update({"held against a case": False}), "was about another held against a case"),
    "another solver": (PROVED, lambda c: c[ALONE]["solver"].update(sha256="0"), "was about another solver"),
    "programs that nobody read again": (PROVED, lambda c: c[PROGRAMS].update({"lifted again": False}), "the programs were not lifted again"),
    "a confirmation without an engine": (REFUTED, lambda c: c[ALONE].update({"exit status": 0}), "claims to have confirmed a difference"),
    "a difference that nobody confirms": (REFUTED, lambda c: c[PROGRAMS].update({"exit status": 2}), "no independent engine confirms"),
    "a doubt": (REFUTED, lambda c: _none(c, PROGRAMS, doubt="no engine has run the right program"), "no independent engine confirms"),
    "no replay": (REFUTED, lambda c: _none(c, PROGRAMS, replays=[]), "no independent engine confirms"),
    "a replay on one side": (
        REFUTED,
        lambda c: _none(c, PROGRAMS, replays=[r for r in c[PROGRAMS]["replays"] if r["side"] == "left"]),
        "no independent engine confirms",
    ),
    "a replay of our own model": (
        REFUTED,
        lambda c: _none(c, PROGRAMS, replays=[{**r, "independent": False} for r in c[PROGRAMS]["replays"]]),
        "no independent engine confirms",
    ),
    "a replay that ends in another way": (
        REFUTED,
        lambda c: _none(c, PROGRAMS, replays=[{**r, "result": "disagrees" if r["side"] == "right" else r["result"]} for r in c[PROGRAMS]["replays"]]),
        "no independent engine confirms",
    ),
    "another input in doubt": (
        REFUTED,
        lambda c: c[PROGRAMS]["open"].append("the functions differ on the input t1 as well, but native contradicts itself about the left function"),
        "native contradicts itself about the left function",
    ),
    "a fault in doubt": (REFUTED, lambda c: c[PROGRAMS].update({"signal contrast": _fault("native contradicts itself")}), "but native contradicts itself"),
}


@pytest.mark.parametrize("name", OBJECTIONS)
def test_a_verdict_counts_only_if_both_checks_bear_it_out(attempts, copy, monkeypatch, name):
    case, change, words = OBJECTIONS[name]
    said = reports(attempts, case)
    change(said)
    monkeypatch.setattr(judge, "ask", lambda *_: said)
    found = judged(copy(case), fresh=True)
    assert found["state"] == judge.INVALID and any(words in problem for problem in found["problems"]), found
    assert not judge.counts(found, FROZEN["comparisons"][case])


def test_a_confirmed_fault_on_another_input_does_not_spoil_a_difference(attempts, copy, monkeypatch):
    said = reports(attempts, REFUTED)
    said[PROGRAMS]["signal contrast"] = _fault("")
    monkeypatch.setattr(judge, "ask", lambda *_: said)
    assert judge.counts(judged(copy(REFUTED), fresh=True), FROZEN["comparisons"][REFUTED])


def test_an_input_that_no_engine_can_run_does_not_spoil_a_difference(attempts, copy, monkeypatch):
    """No process can use some addresses. Such an input is no evidence, and engines have confirmed the difference on another one."""
    said, why = reports(attempts, REFUTED), "no independent engine has run the left function"
    said[PROGRAMS]["not run"] = [f"the functions differ on the input t1 as well, but {why}"]
    said[PROGRAMS]["signal contrast"] = _fault(why, unseen=True)
    monkeypatch.setattr(judge, "ask", lambda *_: said)
    assert judge.counts(judged(copy(REFUTED), fresh=True), FROZEN["comparisons"][REFUTED])


@pytest.mark.parametrize("case", [PROVED, REFUTED])
def test_the_same_reports_without_a_change_are_enough(attempts, copy, monkeypatch, case):
    monkeypatch.setattr(judge, "ask", lambda *_: reports(attempts, case))
    assert judge.counts(judged(copy(case), fresh=True), FROZEN["comparisons"][case])


@pytest.mark.parametrize("claim", ["safety", "termination"])
def test_an_open_question_of_another_claim_does_not_spoil_the_proof(attempts, copy, monkeypatch, claim):
    """That is so for `strlen` and for `s122-llvm`. Their results are equal, although both functions read outside of their memory."""
    said = reports(attempts, PROVED)
    for name in judge.CHECKS:
        assert set(said[name]["claims"]) == {"equivalence", "safety", "termination"}
        _open(said, name, claim)
    monkeypatch.setattr(judge, "ask", lambda *_: said)
    found, entry = judged(copy(PROVED), fresh=True), FROZEN["comparisons"][PROVED]
    assert judge.counts(found, entry) and "equivalence" in found["claims"] and claim not in found["claims"]
    # A comparison that needs this claim, too, would not be settled by it.
    evidence, needy = {"verdict": EQUIVALENT, "manifest sha256": said[ALONE]["bundle sha256"]}, {**entry, "needs": ["equivalence", claim]}
    problems = list(judge.objections(said, evidence, needy, FROZEN["solver"]))
    assert problems == [f"the check {name} does not show {claim}: coverage-start needs unsat and got sat" for name in judge.CHECKS]


def test_the_right_answer_to_another_question_is_not_enough(attempts):
    """A proof does not help a comparison that has to come out different, and the other way round."""
    proved, refuted = (judged(attempts[name]) for name in (PROVED, REFUTED))
    assert not judge.counts(proved, FROZEN["comparisons"][REFUTED]) and not judge.counts(refuted, FROZEN["comparisons"][PROVED])


# ------------------------------------------------------- when a check is used again


def test_the_digest_of_the_rules_says_so_if_one_of_their_files_is_missing(tmp_path, monkeypatch):
    """Without any one of them, no record of a check with all of them fits."""
    for name in judge.RULES:
        shutil.copyfile(judge.HERE / name, tmp_path / name)
    whole = judge.policy()
    monkeypatch.setattr(judge, "HERE", tmp_path)
    assert judge.policy() == whole
    seen = {whole}
    for name in judge.RULES:
        (tmp_path / name).rename(tmp_path / "aside")
        seen.add(judge.policy())
        (tmp_path / "aside").rename(tmp_path / name)
    assert len(seen) == 1 + len(judge.RULES) and judge.policy() == whole


def test_a_check_is_used_again_for_the_same_files_and_rules_only(copy, monkeypatch):
    folder, asked = copy(PROVED), []
    before = judge.ask
    monkeypatch.setattr(judge, "ask", lambda *arguments: asked.append(1) or before(*arguments))
    first = judged(folder)
    assert judged(folder) == first and not asked
    again = judged(folder, fresh=True)
    assert len(asked) == 1 and {**again, "check": ""} == {**first, "check": ""}
    monkeypatch.setattr(judge, "policy", lambda: "other rules")
    assert judged(folder)["state"] == judge.FINISHED and len(asked) == 2
    # Another seal is another attempt, even if every file says the same.
    edited(folder / "record.json", lambda record: record["machine"].update(remark="the same machine"))
    seal(folder)
    assert judged(folder)["state"] == judge.FINISHED and len(asked) == 3


def test_a_check_that_somebody_changed_is_not_used(copy, monkeypatch):
    folder, asked = copy(PROVED), []
    before = judge.ask
    monkeypatch.setattr(judge, "ask", lambda *arguments: asked.append(1) or before(*arguments))
    (check,) = (folder.parents[1] / "checks" / folder.name).iterdir()
    edited(check / "check.json", lambda saved: saved["checks"][ALONE].update(queries=63, discharged=63))
    assert judged(folder)["obligations"] == 62 and asked


# ---------------------------------------------- failures around an attempt stay visible


def test_a_check_that_cannot_run_says_nothing_about_the_attempt(copy, monkeypatch, tmp_path):
    folder = copy(PROVED)
    other = tmp_path / "solver"
    other.write_text("another program")
    monkeypatch.setattr(candidate, "solver_here", lambda: other)
    found = judged(folder)
    assert (found["state"], found["reason"]) == (judge.UNCHECKED, "the solver here is not the one that was frozen")
    row = candidate.decided([PROVED], FROZEN, Places(work=folder.parents[1]))[PROVED]
    assert row["counts"] is None and row["excluded"] == {folder.name: "unchecked: the solver here is not the one that was frozen"}


def test_a_check_that_is_cut_off_says_nothing_about_the_attempt(copy):
    folder = copy(PROVED)
    hasty = json.loads(json.dumps(FROZEN))
    hasty["plan"]["budgets"]["standard"]["seconds"] = 0
    with pytest.raises(judge.Unfinished, match="the check without packages ended with status -9 and without a report"):
        judge.checked(folder, "seal", hasty, candidate.solver_here(), folder.parents[1] / "checks", fresh=True)


def test_an_attempt_that_was_cut_off_stays_visible(copy):
    folder = copy(PROVED)
    (folder / judge.SEAL).unlink()
    assert judged(folder) == {"state": judge.CRASHED, "reason": "something cut the attempt off, and it has no complete record"}
    judge.begin(folder)
    (folder / judge.RUNNER).write_text(json.dumps({"process": os.getpid(), "boot": "another start of the machine"}))
    assert judged(folder)["state"] == judge.CRASHED
    row = candidate.decided([PROVED], FROZEN, Places(work=folder.parents[1]))[PROVED]
    assert row["counts"] is None and row["why"].startswith("crashed: something cut the attempt off")


# ---------------------------------------------------------- how a run can end

ENDINGS = {
    "timed_out": ({"stopped at the limit": True, "exit status": -signal.SIGKILL, "wall seconds": 900.2}, ""),
    "out_of_memory": ({"exit status": -signal.SIGKILL}, ""),
    "crashed": ({"exit status": -signal.SIGSEGV}, ""),
    "blocked_before_start": ({"exit status": judge.ERROR_STATUS}, "error: cannot read x: No such file or directory\n"),
}


@pytest.mark.parametrize("state", ENDINGS)
def test_a_run_that_gave_no_verdict_says_how_it_ended(copy, state):
    """Whatever evidence lies there, nothing is read from it."""
    folder = copy(PROVED)
    changes, log = ENDINGS[state]
    _run(folder, **changes)
    (folder / "verify.log").write_text(log)
    seal(folder)
    found = judged(folder)
    assert found["state"] == state and "verdict" not in found and not judge.counts(found, FROZEN["comparisons"][PROVED])


@pytest.mark.parametrize(("log", "state"), [("Traceback (most recent call last):\nKeyError: 'a'\n", "crashed"), ("Traceback:\nMemoryError\n", "out_of_memory")])
def test_an_exception_is_told_from_a_wrong_case(copy, log, state):
    folder = copy(PROVED)
    _run(folder, **{"exit status": judge.ERROR_STATUS})
    (folder / "verify.log").write_text(log)
    seal(folder)
    assert judged(folder)["state"] == state


# ------------------------------------------------------------------ the plan


def answer(state, verdict=None, assistance="automatic"):
    claim = {judge.CLAIM: judge.FOLLOWS} if verdict == EQUIVALENT else {}
    return {"state": state, "reason": "", **({"verdict": verdict, "assistance": assistance} if verdict else {}), **claim}


PROOF, MISTAKE, OPEN = (answer("finished", verdict) for verdict in (EQUIVALENT, DIFFERENT, UNDECIDED))


@pytest.mark.parametrize(
    ("answers", "tried"),
    [
        ([PROOF], 1),
        # A wrong answer is an answer. Nobody may try again until a better one comes.
        ([MISTAKE, PROOF], 1),
        ([answer("invalid_evidence"), PROOF], 1),
        ([answer("unchecked"), PROOF], 1),
        ([OPEN, PROOF], 2),
        ([answer("timed_out"), PROOF], 2),
        ([answer("out_of_memory"), answer("timed_out")], 2),
        ([answer("crashed"), PROOF], 1),
        ([answer("blocked_before_start"), PROOF], 1),
    ],
)
def test_the_plan_decides_about_a_second_attempt(monkeypatch, answers, tried):
    used = []
    monkeypatch.setattr(candidate, "attempt", lambda name, budget, frozen, work, say: used.append(budget))
    monkeypatch.setattr(candidate, "judged", lambda *_: answers[len(used) - 1])
    assert candidate.run(PROVED, FROZEN, say=quiet) == answers[tried - 1]
    assert used == ["standard", "long"][:tried]


def test_the_budgets_grow():
    small, large = (FROZEN["plan"]["budgets"][name] for name in FROZEN["plan"]["order"])
    assert small["query_seconds"] < large["query_seconds"] and small["seconds"] < large["seconds"]


@pytest.mark.parametrize(
    ("rows", "counts", "why"),
    [
        ([], None, "no attempt"),
        ([("1", "standard", PROOF)], "1", ""),
        # The first one that counts, in the order of the budgets and then of time.
        ([("1", "long", PROOF), ("2", "standard", PROOF), ("3", "standard", PROOF)], "2", ""),
        ([("1", "standard", OPEN), ("2", "long", PROOF)], "2", ""),
        ([("1", "standard", answer("invalid_evidence")), ("2", "standard", PROOF)], "2", ""),
        ([("1", "standard", answer("timed_out")), ("2", "long", answer("out_of_memory"))], None, "out_of_memory: "),
        ([("1", "standard", MISTAKE)], None, "DIFFERENT: "),
        # Whatever came first, and however often: a contradiction settles nothing.
        ([("1", "standard", PROOF), ("2", "long", MISTAKE)], None, "two attempts contradict each other: 1 and 2"),
        ([("1", "standard", MISTAKE), ("2", "standard", PROOF), ("3", "standard", PROOF)], None, "two attempts contradict each other: 1 and 2"),
        # That also holds for an answer on record that nobody can check now.
        ([("1", "standard", {**answer("unchecked"), "reported": DIFFERENT}), ("2", "standard", PROOF)], None, "two attempts contradict each other: 1 and 2"),
        ([("1", "standard", PROOF), ("2", "standard", {**answer("unavailable"), "reported": DIFFERENT})], None, "two attempts contradict each other: 1 and 2"),
        (
            [("1", "standard", PROOF), ("2", "standard", {**answer("invalid_evidence"), "reported": DIFFERENT})],
            None,
            "two attempts contradict each other: 1 and 2",
        ),
        ([("1", "standard", {**answer("unchecked"), "reported": EQUIVALENT}), ("2", "standard", PROOF)], "2", ""),
        # As long as nobody knows what became of a run, it could be the one that says no.
        ([("1", "standard", PROOF), ("2", "standard", answer("missing"))], None, "missing: "),
        ([("1", "standard", PROOF), ("2", "standard", answer("lost"))], "1", ""),
        ([("1", "standard", answer("finished", EQUIVALENT, "assisted"))], None, "the search was assisted"),
    ],
)
def test_what_several_attempts_come_to(rows, counts, why):
    found = candidate.decision(PROVED, FROZEN, rows)
    assert (found["counts"], found["why"]) == (counts, why)
    # Every attempt that does not count by itself is named, with the reason.
    assert found["excluded"].keys() == {name for name, _, a in rows if not judge.counts(a, FROZEN["comparisons"][PROVED])}
    assert all(found["excluded"].values())


def test_two_attempts_that_contradict_each_other_settle_nothing(attempts, copy, monkeypatch):
    """Both with files that fit and with checks that agree. The real checks would never do that, so here a stand-in does."""
    folder = copy(PROVED)
    second = folder.with_name("20270101T000000Z-" + folder.name.partition("-")[2])
    shutil.copytree(folder, second)
    _record(second, attempt=second.name, folder=str(second))
    record = json.loads((second / "record.json").read_text())
    _run(second, command=judge.command(FROZEN, PROVED, FROZEN["plan"]["budgets"]["standard"], record["machine"]["python program"], str(second)))
    edited(second / "record.json", lambda r: r["run"].update({"process": r["run"]["command"], "exit status": 1, "started": _time_of(second)}))
    _result(second, verdict=DIFFERENT)
    log = second / "verify.log"
    log.write_text(log.read_text().replace(f"{EQUIVALENT}: ", f"{DIFFERENT}: "))
    seal(second)

    def ask(bundle, case, out, *_):
        proof, difference = reports(attempts, PROVED), reports(attempts, REFUTED)
        if bundle.parent == folder:
            return proof
        about = {key: proof[ALONE][key] for key in ("case sha256", "solver")}
        return {name: {**difference[name], **about, "bundle sha256": series.sha256((bundle / "manifest.json").read_bytes())} for name in judge.CHECKS}

    monkeypatch.setattr(judge, "ask", ask)
    assert [judged(f, fresh=True).get("verdict") for f in (folder, second)] == [EQUIVALENT, DIFFERENT]
    row = candidate.decided([PROVED], FROZEN, Places(work=folder.parents[1]))[PROVED]
    assert (row["counts"], row["why"]) == (None, f"two attempts contradict each other: {folder.name} and {second.name}")


def _time_of(folder):
    stamp = folder.name.partition("Z")[0]
    return f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}T{stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}.000+00:00"


# ----------------------------------------------------------- the command line


@pytest.mark.parametrize(
    ("arguments", "words"),
    [
        (["run", "s999-gcc"], "there is no comparison 's999-gcc'"),
        (["run", "s000-gcc", "--variant", "nothing"], "s000-gcc has no variant 'nothing', only wrong-lane"),
        (["run", "strlen", "--variant", "wrong-lane"], "strlen has no variant 'wrong-lane', only the original"),
        (["run", "strlen", "--series", "nobody"], "there is no series 'nobody'"),
    ],
)
def test_a_name_that_nobody_defined_is_refused(monkeypatch, capsys, arguments, words):
    monkeypatch.setattr(candidate, "attempt", lambda *_: pytest.fail("this must not run"))
    monkeypatch.setattr("sys.argv", ["candidate.py", *arguments])
    assert candidate.main() == 3 and words in capsys.readouterr().err


@pytest.fixture
def stand_ins(monkeypatch):
    """The command line without real runs: what was run, and which cases count."""
    ran, good = [], set()
    monkeypatch.setattr(candidate, "run", lambda name, frozen, say: ran.append(name))
    monkeypatch.setattr(
        candidate, "decided", lambda names, frozen: {n: {"counts": n if n in good else None, "why": "timed_out: ", "excluded": {}} for n in names}
    )
    return ran, good


@pytest.mark.parametrize(("good", "status"), [({"paper_example", "strlen"}, 0), ({"strlen"}, 1)])
def test_a_batch_fails_unless_every_case_comes_out_as_expected(monkeypatch, capsys, stand_ins, good, status):
    stand_ins[1].update(good)
    monkeypatch.setattr("sys.argv", ["candidate.py", "run", "paper_example", "strlen", "--series", "trial"])
    assert candidate.main() == status
    said = capsys.readouterr().out
    assert f"{len(good)} of 2 as expected" in said and ("paper_example is open" in said) == (status == 1)


def test_pending_leaves_out_only_what_is_settled(monkeypatch, capsys, stand_ins):
    ran, good = stand_ins
    good.add("strlen")
    monkeypatch.setattr("sys.argv", ["candidate.py", "run", "--pending", "paper_example", "strlen", "--series", "trial"])
    assert candidate.main() == 1 and ran == ["paper_example"]


def test_a_list_of_what_would_run_runs_nothing(monkeypatch, capsys, stand_ins):
    ran, good = stand_ins
    good.add("strlen")
    monkeypatch.setattr("sys.argv", ["candidate.py", "run", "--pending", "--dry-run", "paper_example", "strlen", "--series", "trial"])
    assert candidate.main() == 0 and ran == []
    assert "candidate: paper_example would run" in capsys.readouterr().out


def test_a_checkout_with_changes_starts_no_run_that_could_not_count(tmp_path, monkeypatch, capsys, stand_ins):
    """Its record would say so, and the judge would turn it down. That is known before the run."""
    monkeypatch.setattr(series, "SERIES", tmp_path)
    (tmp_path / "one.json").write_text(json.dumps(NAMED))
    monkeypatch.setattr(candidate, "changed", lambda: True)
    monkeypatch.setattr("sys.argv", ["candidate.py", "run", "strlen", "--series", "one"])
    assert candidate.main() == 3 and stand_ins[0] == [] and "changes that are in no commit" in capsys.readouterr().err


# ----------------------------------------------------------------- the ledger


def places_in(top):
    return Places(top / "work", top / "ledgers", top / "published", top / "validated", top / "frozen.json", top)


def belongs(folder, frozen, revision):
    """Turn a copy of a trial into an attempt of a frozen series that started from this commit."""
    record = json.loads((folder / "record.json").read_text())
    name, place = record["comparison"]["case"], str(pathlib.Path(record["folder"]).with_name(folder.name))
    name += f"-{record['comparison']['variant']}" if record["comparison"]["variant"] else ""
    command = judge.command(frozen, name, frozen["plan"]["budgets"]["standard"], record["machine"]["python program"], place)
    _record(folder, attempt=folder.name, series=frozen["series"], folder=place, revision=revision, **{"frozen sha256": series.digest(frozen)})
    _run(folder, command=command, process=command)
    seal(folder)
    return {"attempt": folder.name, "comparison": name, "budget": "standard", "commit": revision["commit"]}


@pytest.fixture(scope="module")
def recorded(attempts, tmp_path_factory):
    """Both attempts in a frozen series of their own, with a ledger, the packed files and the launches."""
    top = tmp_path_factory.mktemp("recorded")
    places = places_in(top)
    (top / "series").mkdir()
    (top / "series" / "one.json").write_text(json.dumps(NAMED))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(series, "SERIES", top / "series")
        for folder in attempts.values():
            copy = shutil.copytree(folder, places.work / "attempts" / folder.name.replace("-trial", "-one"))
            history.launch("one", NAMED, belongs(copy, NAMED, {"commit": "a" * 64, "changed since": False}), places)
        assert candidate.collect("one", places, places.ledgers)["open"] == []
    shutil.rmtree(places.work)
    return top


@pytest.fixture
def published(recorded, tmp_path, monkeypatch):
    """A copy of all that, as the report finds it in another clone. It has no attempts in its work folder."""
    shutil.copytree(recorded, tmp_path, dirs_exist_ok=True)
    monkeypatch.setattr(series, "SERIES", tmp_path / "series")
    return places_in(tmp_path)


@pytest.fixture
def current(published, monkeypatch):
    """The same, and the plan names this series. So it has to speak for the version that is here."""
    monkeypatch.setitem(series.PLAN, "series", "one")
    return published


def of(attempts, name):
    return attempts[name].name.replace("-trial", "-one")


def checked(places):
    return candidate.check("one", [PROVED, REFUTED], places, say=quiet)


def test_the_ledger_says_what_counts_and_why_the_rest_does_not(attempts, published):
    found = candidate.standing("one", published)
    assert {name for name, row in found["decisions"].items() if row["counts"]} == {PROVED, REFUTED}
    assert found["decisions"][PROVED]["counts"] == of(attempts, PROVED)
    assert found["decisions"]["strlen"] == {"counts": None, "why": "no attempt", "excluded": {}}
    assert [row["comparison"] for row in found["attempts"]] == [PROVED, REFUTED]


def test_a_packed_file_that_changed_no_longer_counts(attempts, published):
    path = published.ledgers / f"{of(attempts, PROVED)}.tar.xz"
    path.write_bytes(path.read_bytes() + bytes(1))
    words = f"the packed file of {of(attempts, PROVED)} in {path} is not the one on record"
    row = candidate.standing("one", published)["decisions"][PROVED]
    assert row["counts"] is None and row["why"] == f"invalid_evidence: {words}"
    assert checked(published)["problems"][0] == words


UNCHECKED = "unchecked: nobody has checked it by today's rules"
CHANGED = {
    "other rules": (lambda patch: patch.setattr(judge, "policy", lambda: "other rules"), UNCHECKED, UNCHECKED),
    "another tool": (
        lambda patch: patch.setattr(series, "source_digest", lambda *_: "0" * 64),
        "the series one was frozen for another version of the tool",
        UNCHECKED,
    ),
    "another record": (
        lambda _: (series.SERIES / "one.json").write_text(json.dumps({**NAMED, "note": ""})),
        "the series one was frozen for something else than what is here: note",
        "invalid_evidence: line 1 of one.launches",  # The first line of this log has the digest of the frozen record.
    ),
}


@pytest.mark.parametrize("what", CHANGED)
@pytest.mark.parametrize("plan", ["the plan names it", "the plan names another one"])
def test_an_entry_holds_only_for_the_tool_the_record_and_the_rules_that_it_was_judged_by(published, monkeypatch, what, plan):
    change, now, later = CHANGED[what]
    if plan == "the plan names it":
        monkeypatch.setitem(series.PLAN, "series", "one")
    change(monkeypatch)
    found = candidate.standing("one", published)
    assert not any(row["counts"] for row in found["decisions"].values())
    assert found["decisions"][PROVED]["why"].startswith(now if plan == "the plan names it" else later)


def test_a_check_by_a_later_tool_does_not_make_old_runs_current(attempts, current, monkeypatch):
    """The later tool accepts the evidence. The runs are still those of the tool that made them."""
    monkeypatch.setattr(series, "source_digest", lambda *_: "0" * 64)
    assert candidate.check("one", [PROVED, REFUTED], current, record=True, say=quiet)["problems"] == []
    found = candidate.standing("one", current)
    assert found["problems"] == ["the series one was frozen for another version of the tool"]
    assert {row["why"] for row in found["decisions"].values()} == set(found["problems"])
    assert not any(row["counts"] for row in found["decisions"].values())
    # Once the plan names another series, this one is a record of the past, and says what it showed.
    monkeypatch.setitem(series.PLAN, "series", "two")
    found = candidate.standing("one", current)
    assert found["problems"] == [] and found["decisions"][PROVED]["counts"] == of(attempts, PROVED)


def test_a_new_plan_makes_the_old_series_a_record_of_the_past(attempts, current, monkeypatch):
    monkeypatch.setitem(series.PLAN, "version", 1000)
    words = "the series one was frozen for something else than what is here: plan / version"
    assert series.problems("one") == ["one: plan / version"]
    assert candidate.standing("one", current)["decisions"][PROVED] == {"counts": None, "why": words, "excluded": {}}
    monkeypatch.setitem(series.PLAN, "series", "two")
    assert series.problems("one") == []
    assert candidate.standing("one", current)["decisions"][PROVED]["counts"] == of(attempts, PROVED)
    with pytest.raises(series.SeriesError, match=words):
        candidate.chosen("one")


@pytest.mark.parametrize("file", ["is damaged", "is gone"])
def test_a_contradiction_does_not_go_away_with_its_packed_file(attempts, published, file):
    """SYNTHETIC: a second run of the same comparison is on record with the opposite answer. No sound tool gives one."""
    genuine = of(attempts, PROVED)
    other = "20991231T000000Z-" + genuine.partition("-")[2]
    history.launch("one", NAMED, {"attempt": other, "comparison": PROVED, "budget": "standard", "commit": "a" * 64}, published)
    row = next(row for row in history.ledger("one", published)["attempts"] if row["attempt"] == genuine)
    edited(published.ledger("one"), lambda found: found["attempts"].append({**row, "attempt": other, "verdict": DIFFERENT}))
    if file == "is damaged":
        (published.ledgers / f"{other}.tar.xz").write_bytes((published.ledgers / f"{genuine}.tar.xz").read_bytes()[:-1])
    why = f"two attempts contradict each other: {genuine} and {other}"
    assert candidate.standing("one", published)["decisions"][PROVED] | {"excluded": {}} == {"counts": None, "why": why, "excluded": {}}
    assert f"{PROVED} is open, because {why}" in checked(published)["problems"]


def test_what_was_published_says_what_an_attempt_reported():
    """Somebody has changed the row in the ledger. That is noticed, and until it is settled the answer that was published stands against others."""
    entry = history.Entry("one", PROVED, "standard", row={"verdict": UNDECIDED}, published={"verdict": DIFFERENT})
    assert candidate._reported(entry) == {"reported": DIFFERENT}


def test_a_ledger_without_its_frozen_record_says_nothing(published):
    (series.SERIES / "one.json").unlink()
    for ask in (candidate.standing, candidate.collect, history.gather):
        with pytest.raises(series.SeriesError, match="there is no series 'one'"):
            ask("one", published)


def test_a_ledger_that_somebody_wrote_does_not_survive_a_fresh_judgement(attempts, published):
    """The report reads the ledger. This is the test behind it, from the packed files alone."""
    assert checked(published)["problems"] == []
    edited(published.ledger("one"), lambda found: next(r for r in found["attempts"] if r["comparison"] == PROVED).update(verdict=DIFFERENT))
    assert checked(published)["problems"] == [f"{of(attempts, PROVED)} is on record as finished DIFFERENT, and now it is finished EQUIVALENT"]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("used", {"wall seconds": 0.1}),
        ("counters", {"obligations": 1000}),
        ("abstract operations", ["int32-to-float32"]),
        ("kinds of facts", {"heap": 5}),
        ("never entered", {"left": [], "right": ["0x0"]}),
    ],
)
def test_the_page_shows_what_the_packed_file_says_about_a_run(attempts, published, key, value):
    """The ledger repeats it. If somebody changes it there, the change is named, and it is shown nowhere."""

    def shown():
        found = candidate.standing("one", published)
        [row] = [row for row in found["attempts"] if row["comparison"] == PROVED]
        return row, found["problems"], found["decisions"][PROVED]["counts"]

    genuine, problems, counts = shown()
    assert problems == [] and counts == of(attempts, PROVED) and genuine[key] != value
    edited(published.ledger("one"), lambda found: next(r for r in found["attempts"] if r["comparison"] == PROVED).update({key: value}))
    named = [f"the ledger has another {key!r} for {of(attempts, PROVED)} than its packed file"]
    assert shown() == (genuine, named, counts) and checked(published)["problems"] == named


def test_a_check_that_somebody_wrote_does_not_survive_a_fresh_one(attempts, published):
    """The report believes the record of a check. A new check says where that record is wrong."""
    [path] = published.validated.iterdir()
    edited(path, lambda found: found["attempts"][of(attempts, PROVED)]["answer"].update(state="timed_out"))
    edited(path, lambda found: found["attempts"].update(nobody=found["attempts"][of(attempts, PROVED)]))
    [first, second] = checked(published)["problems"]
    assert first.startswith(f"validated/{path.name} says that {of(attempts, PROVED)} is timed_out")
    assert second == f"validated/{path.name} speaks of nobody, and nobody knows such an attempt"


@pytest.mark.parametrize(
    ("change", "words"),
    [
        (lambda one: one["answer"].update(claims=["equivalence", "speed"]), 'answer / claims was ["equivalence", "speed"], and now it is '),
        (lambda one: one["answer"].update(obligations=1000), "answer / obligations was 1000, and now it is "),
        (lambda one: one["answer"].update(assistance="assisted"), 'answer / assistance was "assisted", and now it is "automatic"'),
        (lambda one: one["answer"].update(proved="by hand"), 'answer / proved was "by hand", and now it is not there'),
        (lambda one: one["answer"].pop("reason"), "answer / reason was not there, and now it is "),
        (lambda one: one["checks"]["without packages"].update(discharged=0), "checks / without packages / discharged was 0, and now it is "),
        (lambda one: one["producer"].update(commit="f" * 64), f'producer / commit was "{"f" * 64}", and now it is '),
        (lambda one: one.update({"pack sha256": "0" * 64}), f'pack sha256 was "{"0" * 64}", and now it is '),
    ],
    ids=["a claim", "a number", "who found it", "something new", "something gone", "one of the checks", "who ran it", "another file"],
)
def test_a_check_that_somebody_embellished_does_not_survive_a_fresh_one(attempts, published, change, words):
    """The verdict is the same. The report would still have printed the rest."""
    [path] = published.validated.iterdir()
    edited(path, lambda found: change(found["attempts"][of(attempts, PROVED)]))
    [problem] = checked(published)["problems"]
    assert problem.startswith(f"validated/{path.name} has something else about {of(attempts, PROVED)} than this check. {words}")


def test_a_record_names_the_version_behind_each_check(attempts, published, monkeypatch):
    """A later commit with the same rules checks one run again, and adds that to the record. The other check stays, and still belongs to the earlier commit."""
    [path] = published.validated.iterdir()
    before, say = json.loads(path.read_text()), candidate._said
    monkeypatch.setattr(candidate, "_said", lambda *command: "c" * 64 if command[:2] == ("git", "rev-parse") else say(*command))
    assert candidate.check("one", [PROVED], published, record=True, say=quiet)["problems"] == []
    after = json.loads(path.read_text())["attempts"]
    assert after[of(attempts, REFUTED)] == before["attempts"][of(attempts, REFUTED)]
    assert after[of(attempts, PROVED)]["checker"]["commit"] == "c" * 64 != before["checker"]["commit"]
    both = [version["commit"] for version in candidate.standing("one", published)["checked by"]["versions"]]
    assert sorted(both) == sorted([before["checker"]["commit"], "c" * 64])


def test_a_record_does_not_count_a_check_without_its_result(attempts, published):
    [path] = published.validated.iterdir()
    assert candidate.check("one", [PROVED, REFUTED], published, record=True, say=quiet)["problems"] == []
    edited(path, lambda found: found["attempts"].pop(of(attempts, PROVED)))
    assert checked(published)["problems"] == [f"validated/{path.name} says that {of(attempts, PROVED)} was checked, and not what came out"]


def test_a_series_without_a_ledger_has_nothing_to_check(published, monkeypatch, capsys):
    published.ledger("one").unlink()
    assert "the series one has no ledger. `candidate.py collect` writes one" in checked(published)["problems"]
    monkeypatch.setattr("sys.argv", ["candidate.py", "check", "--series", "never"])
    assert candidate.main() == 3 and capsys.readouterr().err.startswith("candidate: there is no series 'never'")


#: Of a long series, this test judges two short comparisons. One of them has an open claim. `make parity-recheck` judges all.
SHORT = ("vdotr-gcc-wrong-sum", "s122-llvm")


@pytest.mark.parametrize("name", history.names())
def test_the_runs_in_this_repository_are_judged_afresh(name):
    """What the page says about the present tool rests on these files alone."""
    assert series.problems(name) == []
    past = history.gather(name)
    packs = (past.inventory or {}).get("packs", {})
    if packs.get("branch") and subprocess.run(["git", "cat-file", "-e", packs["commit"]], cwd=ROOT, capture_output=True, check=False).returncode:
        pytest.skip(f"this clone does not have the packed files. They come with: git fetch origin {packs['branch']}")
    wanted = SHORT if len(past.requested) > 10 else tuple(past.requested)
    found = candidate.check(name, wanted, fetch=False, say=quiet)
    assert found["problems"] == [] and set(found["checked"]) == {one for one, entry in past.entries.items() if entry.comparison in wanted}


def test_the_check_in_a_packed_file_is_never_used(attempts, published, tmp_path):
    one = of(attempts, PROVED)
    data = (published.ledgers / f"{one}.tar.xz").read_bytes()
    assert {name.split("/")[0] for name in history.members(data, one)} == {"attempts", "checks"}
    history.unpack(data, one, tmp_path / "unpacked")
    assert [p.name for p in (tmp_path / "unpacked").iterdir()] == ["attempts"]


# ------------------------------------------------------------------ the series


def test_a_series_is_frozen_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(series, "SERIES", tmp_path)
    monkeypatch.setattr("sys.argv", ["series.py", "freeze", "one"])
    assert series.main() == 0 and series.frozen("one") == {**FROZEN, "series": "one"} and series.problems("one") == []
    assert series.main() == 1 and "is frozen already" in capsys.readouterr().err


def test_a_series_is_never_frozen_over_another_one(tmp_path, monkeypatch, capsys):
    """Another process writes a record of the same name while this one is at work. The file system refuses the second one."""
    monkeypatch.setattr(series, "SERIES", tmp_path / "series")
    monkeypatch.setattr("sys.argv", ["series.py", "freeze", "one"])
    real, theirs = pathlib.Path.mkdir, tmp_path / "series" / "one.json"

    def mkdir(folder, *words, **named):
        real(folder, *words, **named)
        if folder == theirs.parent:
            theirs.write_text("the record of somebody else\n")

    monkeypatch.setattr(pathlib.Path, "mkdir", mkdir)
    assert series.main() == 1 and "is frozen already" in capsys.readouterr().err
    assert theirs.read_text() == "the record of somebody else\n"


def test_a_frozen_series_has_to_agree_with_the_records(tmp_path, monkeypatch):
    monkeypatch.setattr(series, "SERIES", tmp_path)
    monkeypatch.setitem(series.PLAN, "series", "one")
    changed = json.loads(json.dumps({**FROZEN, "series": "one"}))
    changed["comparisons"][PROVED]["expected"] = DIFFERENT
    (tmp_path / "one.json").write_text(json.dumps(changed))
    assert series.problems("one") == [f"one: comparisons / {PROVED} / expected"]
    with pytest.raises(series.SeriesError, match="frozen for something else"):
        candidate.chosen("one")


def test_a_series_for_another_version_of_the_tool_takes_no_run(tmp_path, monkeypatch):
    """A run could never count there. It is a trial only if somebody asks for one."""
    monkeypatch.setattr(series, "SERIES", tmp_path)
    (tmp_path / "one.json").write_text(json.dumps(NAMED))
    assert candidate.chosen("one")["series"] == "one"
    monkeypatch.setattr(series, "source_digest", lambda *_: "0" * 64)
    with pytest.raises(series.SeriesError, match="the series one was frozen for another version of the tool"):
        candidate.chosen("one")
    assert candidate.chosen("trial")["series"] == series.TRIAL


def test_only_a_clean_checkout_can_add_to_a_frozen_series(copy):
    folder = copy(PROVED)
    frozen = {**FROZEN, "series": "one"}
    renamed = folder.with_name(folder.name.replace("-trial", "-one"))
    folder.rename(renamed)
    for revision, state in (
        ({"commit": "", "changed since": False}, judge.INVALID),
        ({"commit": "a" * 64, "changed since": True}, judge.INVALID),
        ({"commit": "a" * 64, "changed since": False}, judge.FINISHED),
    ):
        belongs(renamed, frozen, revision)
        found = judged(renamed, frozen)
        assert found["state"] == state and (state == judge.FINISHED or "clean checkout" in found["reason"]), found


@pytest.mark.parametrize(
    ("search", "kind"),
    [({}, "automatic"), ({"candidates": 40, "path": 9}, "automatic"), ({"predicate": "t_%rdi = r_%rdi"}, "assisted"), ({"patterns": ["x"]}, "assisted")],
)
def test_a_search_is_automatic_if_the_case_only_says_how_long_to_look(search, kind):
    assert series.assistance({"search": search}) == kind


def test_a_function_that_may_break_its_calling_convention_gets_no_credit():
    """A byte in rbx leaves the other bits to the caller. Even that much is an exception, and none of the authors' claims needs one."""
    data = described((X86, "places.so", "a_byte_in_rax"), (X86, "places.so", "a_byte_in_rbx"), {"X": 32}, [], results={"Low": 8})
    data["left"] |= {"arguments": {"X": "edi"}, "results": {"Low": "al"}}
    data["right"] |= {"arguments": {"X": "edi"}, "results": {"Low": "bl"}}
    assert series.exceptions(from_mapping(data, ROOT)) == {"right": ["bits 0 to 7 of rbx"]}
    data["left"]["clobbers"] = ["r12"]
    entry = FROZEN["comparisons"][PROVED]
    waived = {**entry, "exceptions": series.exceptions(from_mapping(data, ROOT))}
    assert judge.counts(PROOF, entry) and not judge.counts(PROOF, waived)
    found = candidate.decision(PROVED, {**FROZEN, "comparisons": {PROVED: waived}}, [("1", "standard", PROOF)])
    why = "the left function may change r12 and the right function may change bits 0 to 7 of rbx, against the calling convention"
    assert found == {"counts": None, "why": why, "excluded": {"1": why}}
    assert not any(entry["exceptions"] for entry in FROZEN["comparisons"].values())


def test_a_case_that_asks_for_less_than_the_authors_claim_gets_no_credit(bitwuzla, tmp_path, monkeypatch):
    """A proof for it can be right, and still say nothing about some inputs of the theorem (N15)."""
    entry, path = FROZEN["comparisons"]["s000-gcc"], tmp_path / "s000-gcc.toml"
    text = (ROOT / entry["case file"]["path"]).read_text()
    assert text.count("#x000000000000000f") == 2
    path.write_text(text.replace("(bvule Rdi #x000000000000000f)", "(bvule Rdi #x000000000000000e)").replace("../", f"{ROOT / 'parity'}/"))
    narrow = {**entry, "case file": {"path": "s000-gcc.toml", "sha256": series.sha256(path.read_bytes())}}

    def why(entry):
        found = candidate.decision("s000-gcc", {**FROZEN, "comparisons": {"s000-gcc": entry}}, [("1", "standard", PROOF)])
        assert (found["counts"] is None) == (not judge.counts(PROOF, entry)) == bool(found["why"])
        return found["why"]

    assert why(entry) == ""
    assert why(narrow) == "nobody has shown that s000-gcc.toml asks for all that the authors claim"
    # Somebody asks the solver. The answer does not help this case, and it does not hurt the real one either.
    record = {"comparisons": {"s000-gcc": transfer.examine("s000-gcc", bitwuzla, path=path)}}
    monkeypatch.setattr(judge, "TRANSFER", tmp_path / "transfer.json")
    judge.TRANSFER.write_text(json.dumps(record))
    lost = "ours asks for this: contract: count is at most 15. Theirs is also about other inputs, as with rdi = 0xf"
    assert why(narrow) == f"s000-gcc.toml asks for less than the authors claim: {lost}"
    assert why(entry) == "nobody has shown that parity/cases/s000-gcc.toml asks for all that the authors claim"
    # The paper has no theorem about a variant, so there is nothing that it could fall short of.
    assert not judge.barred(FROZEN["comparisons"]["s000-gcc-wrong-lane"])


def test_a_proof_counts_only_if_the_solver_has_just_said_that_the_claim_follows(attempts, copy, monkeypatch):
    """``transfer.json`` says so for the case file, and gives no credit. An answer that leaves the question out gives none either."""
    entry, name = FROZEN["comparisons"][PROVED], attempts[PROVED].name
    found = judged(attempts[PROVED])
    assert found[judge.CLAIM] == judge.FOLLOWS and judge.counts(found, entry)
    for said, why in (
        ({key: value for key, value in found.items() if key != judge.CLAIM}, "nobody has asked the solver whether the authors' claim follows from it"),
        ({**found, judge.CLAIM: "the proof shows less than the authors claim: one input"}, "the proof shows less than the authors claim: one input"),
    ):
        assert not judge.barred(entry) and not judge.counts(said, entry)
        assert candidate.decision(PROVED, FROZEN, [(name, "standard", said)]) == {"counts": None, "why": why, "excluded": {name: why}}
    # A solver that does not answer in time has said nothing about the proof.
    real, silent = transfer.implied, "every state that their claim allows is one that ours allows"

    def out_of_time(*of):
        answers = real(*of)
        answers["questions"]["domain"]["answer"] = "unknown"
        return {**answers, "holds": False, "lost": ["something"]}

    monkeypatch.setattr(transfer, "implied", out_of_time)
    assert judged(copy(PROVED)) == {"state": "unchecked", "reason": f"the solver says unknown about the authors' claim: {silent}"}


def test_without_the_questions_or_the_answers_no_proof_counts(attempts, copy, tmp_path, monkeypatch):
    """The scripts of the reviews copy a part of the repository. What is missing there costs credit, and nothing stops with an error."""
    entry = FROZEN["comparisons"][PROVED]
    monkeypatch.setattr(judge, "TRANSFER", tmp_path / "transfer.json")
    assert not judge.counts(judged(attempts[PROVED]), entry)
    assert judge.barred(entry) == f"nobody has shown that parity/cases/{PROVED}.toml asks for all that the authors claim"
    monkeypatch.setitem(sys.modules, "transfer", None)  # Python takes this for a module that is not there.
    found = judged(copy(PROVED))
    assert found["state"] == judge.UNCHECKED and found["reason"].startswith("nobody can ask whether the authors' claim follows: "), found
    assert judged(copy(REFUTED))["verdict"] == DIFFERENT


def test_the_solver_is_asked_about_the_evidence_itself(attempts, bitwuzla):
    """The questions about a proof are the ones about its case file, word for word. Another contract than the frozen one gets no answer."""
    evidence, entry = attempts[PROVED] / "bundle", FROZEN["comparisons"][PROVED]
    asked = transfer.implied(PROVED, bundle.read(evidence).problem, bitwuzla)
    whole = transfer.examine(PROVED, bitwuzla)
    assert asked == {key: whole[key] for key in asked} and asked["holds"] and len(asked["questions"]) == 4
    other = {**entry, "contract": {**entry["contract"], "sha256": "0" * 64}}
    assert judge.claim(evidence, entry, candidate.solver_here()) == judge.FOLLOWS
    assert judge.claim(evidence, other, candidate.solver_here()) == f"the contract of {PROVED} is not the one that was frozen"


def test_every_comparison_can_get_credit():
    """The record of the 59 claims is the one of these case files."""
    assert {name: why for name, entry in FROZEN["comparisons"].items() if (why := judge.barred(entry))} == {}


def test_every_comparison_leaves_the_search_to_the_tool():
    assert {entry["assistance"] for entry in FROZEN["comparisons"].values()} == {"automatic"}
    assert len(FROZEN["comparisons"]) == 59 + len(contracts.variants())
