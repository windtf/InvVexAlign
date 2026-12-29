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

import candidate
import contracts
import judge
import pytest
import series
import transfer
import watching
from building import ROOT, X86, described

from invexalign.case import from_mapping
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED

PROVED, REFUTED = "sum1d-gcc", "s000-gcc-wrong-lane"
FROZEN = series.now(series.TRIAL)
ALONE, PROGRAMS = judge.CHECKS


def quiet(_):
    pass


@pytest.fixture(scope="module")
def attempts(tmp_path_factory):
    """Two real attempts in a scratch folder, and each has been judged once."""
    work = tmp_path_factory.mktemp("candidate")
    folders = {name: candidate.attempt(name, "standard", FROZEN, work, quiet) for name in (PROVED, REFUTED)}
    for folder in folders.values():
        candidate.judged(folder, FROZEN, work)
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
    return candidate.judged(folder, frozen, folder.parents[1], **options)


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
    "evidence that somebody replaced": (lambda f: _run(f, **{"manifest sha256": "0" * 64}), "not the one that the run left behind"),
    "other settings of the search": (_another_case, "or about one with other settings: search"),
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


# ------------------------------------------------------ what the checks have to say


def _none(checks, name, **changes):
    checks[name].update(changes)


def _open(checks, name, claim):
    """What the checker reports if one question has the wrong answer, and what it still shows then."""
    found = checks[name]
    kept = [other for other in found["claims"] if claim != "equivalence" and other != claim]
    lacks = {other: ["coverage-start needs unsat and got sat"] if other not in kept else [] for other in found["lacking"]}
    found.update(claims=kept, lacking=lacks, discharged=found["queries"] - 1)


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
    row = candidate.decided([PROVED], FROZEN, folder.parents[1])[PROVED]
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
    row = candidate.decided([PROVED], FROZEN, folder.parents[1])[PROVED]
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
    return {"state": state, "reason": "", **({"verdict": verdict, "assistance": assistance} if verdict else {})}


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
        ([("1", "standard", PROOF), ("2", "long", MISTAKE)], None, "two attempts contradict each other"),
        ([("1", "standard", MISTAKE), ("2", "standard", PROOF), ("3", "standard", PROOF)], None, "two attempts contradict each other"),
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
    row = candidate.decided([PROVED], FROZEN, folder.parents[1])[PROVED]
    assert (row["counts"], row["why"]) == (None, "two attempts contradict each other")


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
    monkeypatch.setattr("sys.argv", ["candidate.py", "run", "paper_example", "strlen"])
    assert candidate.main() == status
    said = capsys.readouterr().out
    assert f"{len(good)} of 2 as expected" in said and ("paper_example is open" in said) == (status == 1)


def test_pending_leaves_out_only_what_is_settled(monkeypatch, capsys, stand_ins):
    ran, good = stand_ins
    good.add("strlen")
    monkeypatch.setattr("sys.argv", ["candidate.py", "run", "--pending", "paper_example", "strlen"])
    assert candidate.main() == 1 and ran == ["paper_example"]


# ----------------------------------------------------------------- the ledger


@pytest.fixture
def published(attempts, tmp_path, monkeypatch):
    """A frozen series with both attempts, in a ledger with packed files, as the report finds it."""
    monkeypatch.setattr(series, "SERIES", tmp_path / "series")
    (tmp_path / "series").mkdir()
    (tmp_path / "series" / "trial.json").write_text(json.dumps(FROZEN))
    ledgers, packs = tmp_path / "ledgers", tmp_path / "packs"
    candidate.collect(FROZEN, attempts[PROVED].parents[1], ledgers, packs)
    return ledgers, packs


def standing(published):
    ledgers, packs = published
    return candidate.standing("trial", ledgers, (packs,))


def test_the_ledger_says_what_counts_and_why_the_rest_does_not(attempts, published):
    found = standing(published)
    assert {name for name, row in found["decisions"].items() if row["counts"]} == {PROVED, REFUTED}
    assert found["decisions"][PROVED]["counts"] == attempts[PROVED].name
    assert found["decisions"]["strlen"] == {"counts": None, "why": "no attempt", "excluded": {}}
    assert [row["comparison"] for row in found["attempts"]] == [PROVED, REFUTED]


def test_a_packed_file_that_changed_no_longer_counts(attempts, published):
    path = published[1] / f"{attempts[PROVED].name}.tar.xz"
    path.write_bytes(path.read_bytes() + bytes(1))
    row = standing(published)["decisions"][PROVED]
    assert row["counts"] is None and row["why"] == "invalid_evidence: its packed file is not the one that was judged"
    assert candidate.again("trial", *published[:1], published[1:]) == [f"the packed file of {attempts[PROVED].name} is not the one that was judged"]


@pytest.mark.parametrize(
    ("change", "words"),
    [
        (lambda patch: patch.setattr(judge, "policy", lambda: "other rules"), "it was judged by other rules than today's"),
        (lambda patch: patch.setattr(series, "source_digest", lambda *_: "0" * 64), "it is an attempt of another version of the tool"),
        (lambda patch: (series.SERIES / "trial.json").write_text(json.dumps({**FROZEN, "note": ""})), "it was judged for another frozen record"),
        (lambda patch: (series.SERIES / "trial.json").unlink(), "it was judged for another frozen record"),
    ],
    ids=["other rules", "another tool", "another record", "no record"],
)
def test_an_entry_holds_only_for_the_tool_the_record_and_the_rules_that_it_was_judged_by(published, monkeypatch, change, words):
    change(monkeypatch)
    found = standing(published)
    assert not any(row["counts"] for row in found["decisions"].values())
    assert found["decisions"][PROVED]["why"] == f"unchecked: {words}"


def test_a_ledger_that_somebody_wrote_does_not_survive_a_fresh_judgement(published):
    """The report reads the ledger. This is the test behind it, from the packed files alone."""
    ledgers, packs = published
    assert candidate.again("trial", ledgers, (packs,)) == []
    edited(ledgers / "trial.json", lambda found: found["attempts"][0].update(obligations=63))
    (name,) = {row["attempt"] for row in json.loads((ledgers / "trial.json").read_text())["attempts"] if row["obligations"] == 63}
    assert candidate.again("trial", ledgers, (packs,)) == [f"not as in the ledger: attempts / {name} / obligations"]


def _git(folder, *command):
    names = [word for key in ("user.name=Nobody", "user.email=nobody@example.org") for word in ("-c", key)]
    subprocess.run(["git", *names, *command], cwd=folder, check=True, capture_output=True)


def test_packed_files_can_come_from_a_branch_of_their_own(published, tmp_path):
    """They are taken only if they are the ones in the ledger."""
    ledgers, packs = published
    remote, clone, got = (tmp_path / name for name in ("remote", "clone", "got"))
    for folder in (remote, clone):
        folder.mkdir()
        _git(folder, "init", "--quiet", "--initial-branch", "evidence/trial")
    names = sorted(path.name for path in packs.iterdir())

    def fetched():
        return candidate.fetch("trial", ledgers, (tmp_path / "nothing", got), str(remote), clone)

    [problem] = fetched()
    assert problem.startswith("2 packed files are missing here, and there is no branch evidence/trial to get them from: ")
    for path in packs.iterdir():
        shutil.copy(path, remote)
    (remote / names[0]).write_bytes(b"something else")
    _git(remote, "add", ".")
    _git(remote, "commit", "--quiet", "--message", "evidence")
    assert fetched() == [f"the branch evidence/trial does not have the {names[0]} that was judged"]
    assert [path.name for path in got.iterdir()] == names[1:]
    shutil.copy(packs / names[0], remote)
    _git(remote, "commit", "--quiet", "--all", "--message", "the right file")
    assert fetched() == []
    assert all((got / name).read_bytes() == (packs / name).read_bytes() for name in names)
    assert candidate.again("trial", ledgers, (got,)) == []


def test_a_series_without_a_ledger_has_nothing_to_check(published, monkeypatch, capsys):
    _, packs = published
    with pytest.raises(series.SeriesError, match="the series trial has no ledger"):
        candidate.again("trial", packs, (packs,))
    monkeypatch.setattr("sys.argv", ["candidate.py", "check", "--series", "never"])
    assert candidate.main() == 3 and capsys.readouterr().err == "candidate: the series never has no ledger. `candidate.py collect` writes one\n"


#: The series with a ledger in this repository, unless its evidence is too large to be here as well.
LEDGERS = {path.stem: json.loads(path.read_text())["attempts"] for path in sorted(candidate.LEDGERS.glob("*.json"))}
HERE = [name for name, rows in LEDGERS.items() if all((candidate.LEDGERS / f"{row['attempt']}.tar.xz").is_file() for row in rows)]


@pytest.mark.parametrize("name", HERE)
def test_the_runs_in_this_repository_are_judged_afresh(name):
    """What the page says about the present tool rests on these files alone. `make parity-recheck` does the same."""
    if series.of_this_tool(series.frozen(name)):
        assert series.problems(name) == [] and candidate.again(name) == []
    else:
        assert not any(row["counts"] for row in candidate.standing(name)["decisions"].values())


def test_the_check_in_a_packed_file_is_never_used(published, tmp_path):
    ledgers, packs = published
    assert candidate.unpack(json.loads((ledgers / "trial.json").read_text()), tmp_path / "work", (packs,)) == []
    assert [p.name for p in (tmp_path / "work").iterdir()] == ["attempts"]


# ------------------------------------------------------------------ the series


def test_a_series_is_frozen_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(series, "SERIES", tmp_path)
    monkeypatch.setattr("sys.argv", ["series.py", "freeze", "one"])
    assert series.main() == 0 and series.frozen("one") == {**FROZEN, "series": "one"} and series.problems("one") == []
    assert series.main() == 1 and "is frozen already" in capsys.readouterr().err


def test_a_frozen_series_has_to_agree_with_the_records(tmp_path, monkeypatch):
    monkeypatch.setattr(series, "SERIES", tmp_path)
    changed = json.loads(json.dumps({**FROZEN, "series": "one"}))
    changed["comparisons"][PROVED]["expected"] = DIFFERENT
    (tmp_path / "one.json").write_text(json.dumps(changed))
    assert series.problems("one") == [f"one: comparisons / {PROVED} / expected"]
    with pytest.raises(series.SeriesError, match="frozen for something else"):
        candidate.chosen("one")


def test_a_run_with_another_version_of_the_tool_is_a_trial(tmp_path, monkeypatch):
    monkeypatch.setattr(series, "SERIES", tmp_path)
    (tmp_path / "one.json").write_text(json.dumps({**FROZEN, "series": "one"}))
    assert candidate.chosen("one")["series"] == "one"
    monkeypatch.setattr(series, "source_digest", lambda *_: "0" * 64)
    assert candidate.chosen("one")["series"] == series.TRIAL


def test_only_a_clean_checkout_can_add_to_a_frozen_series(copy):
    folder = copy(PROVED)
    frozen = {**FROZEN, "series": "one"}
    renamed = folder.with_name(folder.name.replace("-trial", "-one"))
    folder.rename(renamed)
    record = json.loads((renamed / "record.json").read_text())
    place = str(pathlib.Path(record["folder"]).with_name(renamed.name))
    command = judge.command(frozen, PROVED, frozen["plan"]["budgets"]["standard"], record["machine"]["python program"], place)
    _record(renamed, attempt=renamed.name, series="one", folder=place, **{"frozen sha256": series.digest(frozen)})
    _run(renamed, command=command, process=command)
    for revision, state in (
        ({"commit": "", "changed since": False}, judge.INVALID),
        ({"commit": "a" * 64, "changed since": True}, judge.INVALID),
        ({"commit": "a" * 64, "changed since": False}, judge.FINISHED),
    ):
        _record(renamed, revision=revision)
        seal(renamed)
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


def test_every_comparison_can_get_credit():
    """The record of the 59 claims is the one of these case files."""
    assert {name: why for name, entry in FROZEN["comparisons"].items() if (why := judge.barred(entry))} == {}


def test_every_comparison_leaves_the_search_to_the_tool():
    assert {entry["assistance"] for entry in FROZEN["comparisons"].values()} == {"automatic"}
    assert len(FROZEN["comparisons"]) == 59 + len(contracts.variants())
