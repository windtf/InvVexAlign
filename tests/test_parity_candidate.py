"""What an attempt shows is worked out from its files, and never from what it says about itself (4.1, 9.1, 12).

Two attempts are real, one for each definite verdict. The others are copies of these with something
wrong, most of them with a seal that fits.
"""

import json
import shutil
import signal

import candidate
import contracts
import pytest

from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED

QUICK = candidate.Budget("test", 3, 60, 600)
PROVED, REFUTED = "paper_example", "s000-gcc-wrong-lane"


@pytest.fixture(scope="module")
def attempts(tmp_path_factory):
    """Real attempts, which leave their folders under a scratch one."""
    work = tmp_path_factory.mktemp("candidate")
    return {name: candidate.attempt(name, QUICK, "test", work, say=lambda _: None) for name in (PROVED, REFUTED)}


@pytest.fixture
def copy(attempts, tmp_path):
    """A copy of an attempt that a test may damage."""
    return lambda name: shutil.copytree(attempts[name], tmp_path / name)


def seal(folder):
    (folder / candidate.SEAL).unlink()
    candidate._seal(folder)


def edited(path, change):
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data, indent=1) + "\n")


# ------------------------------------------------------------- what is right


@pytest.mark.parametrize(("name", "verdict"), [(PROVED, EQUIVALENT), (REFUTED, DIFFERENT)])
def test_an_attempt_from_the_command_line_to_checked_evidence(attempts, name, verdict):
    folder, judged = attempts[name], candidate.judge(attempts[name])
    assert (judged["state"], judged["verdict"], judged["problems"]) == (candidate.FINISHED, verdict, [])
    assert candidate.satisfied(name, judged) and candidate.finished(judged)
    record = json.loads((folder / "record.json").read_text())
    steps = ["verify", "recheck without packages", "recheck from the programs", *(["replay"] if verdict == DIFFERENT else [])]
    assert list(record["steps"]) == steps and all((folder / f"{step}.log").is_file() for step in steps)
    assert (record["assistance"], record["profile"], record["series"]) == ("automatic", "historical", "test")
    assert (record["case"], record["variant"]) == (contracts.parent(name), "wrong-lane" if name == REFUTED else None)
    assert record["candidate"]["source sha256"] == candidate.source_digest()
    # Nothing on the command line says which answer is expected.
    assert not any(word in " ".join(record["steps"]["verify"]["command"]) for word in (EQUIVALENT, DIFFERENT, "expect"))


def test_the_check_without_packages_really_has_none(attempts):
    """Without them there is no emulator, so a difference stays open there and is confirmed by the next step."""
    steps = json.loads((attempts[REFUTED] / "record.json").read_text())["steps"]
    command = steps["recheck without packages"]["command"]
    assert command[1:3] == ["-I", "-S"] and steps["recheck without packages"]["exit status"] == candidate.STATUS[UNDECIDED]
    assert steps["recheck from the programs"]["exit status"] == 0


# ------------------------------------------------------------- what is wrong


def altered(folder):
    (folder / "verify.log").write_text((folder / "verify.log").read_text() + "\n")


def with_a_file_too_many(folder):
    (folder / "bundle" / "note.txt").write_text("proved")


def with_a_file_too_few(folder):
    (folder / "bundle" / "obligations" / "entry-contract.smt2").unlink()


@pytest.mark.parametrize(
    ("damage", "words"),
    [
        (altered, "verify.log was changed after the attempt"),
        (with_a_file_too_many, "does not list exactly the files"),
        (with_a_file_too_few, "does not list exactly the files"),
        (lambda folder: (folder / candidate.SEAL).unlink(), "No such file"),
    ],
    ids=["altered", "a file too many", "a file too few", "no seal"],
)
def test_an_attempt_does_not_change_afterwards(copy, damage, words):
    folder = copy(PROVED)
    damage(folder)
    judged = candidate.judge(folder)
    assert judged["state"] == "invalid_evidence" and words in judged["reason"]
    assert not candidate.satisfied(PROVED, judged)


def _result(folder, **changes):
    edited(folder / "bundle" / "result.json", lambda result: result.update(changes))


def _step(folder, step, **changes):
    edited(folder / "record.json", lambda record: record["steps"][step].update(changes))


def _another_case(folder):
    case = json.loads((folder / "bundle" / "case.json").read_text())
    case["contract"]["inputs"]["Rdi"] = 32
    (folder / "bundle" / "case.json").write_text(json.dumps(case))


def _another_program(folder):
    path = folder / "bundle" / "functions" / "right.bin"
    path.write_bytes(path.read_bytes() + bytes(1))


def _renamed(folder):
    edited(folder / "record.json", lambda record: record.update(case="strlen"))


def _changed_by_a_check(folder):
    edited(folder / "bundle" / "manifest.json", lambda manifest: manifest.update(note=""))


#: Files at odds with each other, although the seal fits: how to get there, and what the judge says.
AT_ODDS = {
    "a verdict that the program did not return": (lambda f: _result(f, verdict=DIFFERENT), "does not go with exit status 0"),
    "a verdict that the program did not print": (
        lambda f: (_result(f, verdict=DIFFERENT), _step(f, "verify", **{"exit status": 1})),
        "the log does not show the verdict",
    ),
    "another case": (_another_case, "the evidence is about another case"),
    "another program": (_another_program, "the evidence has another right program"),
    "a stricter profile": (lambda f: _result(f, **{"contract profile": "strict"}), "about another contract profile"),
    "a profile that is never scored": (lambda f: _result(f, **{"contract profile": "diagnostic"}), "about another contract profile"),
    "another name": (_renamed, "the evidence is about another case"),
    "evidence that changed between the steps": (_changed_by_a_check, "a check changed the evidence"),
    "another tool": (lambda f: _step(f, "verify", command=["echo", "EQUIVALENT: all 108 obligations hold"]), "did not start with the command line tool"),
    "a comparison that does not exist": (lambda f: edited(f / "record.json", lambda r: r.update(case="s999-gcc")), "there is no comparison 's999-gcc'"),
}


@pytest.mark.parametrize("name", AT_ODDS)
def test_files_that_do_not_fit_together_show_nothing(copy, name):
    folder = copy(PROVED)
    damage, words = AT_ODDS[name]
    damage(folder)
    seal(folder)
    judged = candidate.judge(folder)
    assert judged["state"] == "invalid_evidence" and words in judged["reason"], judged
    assert "verdict" not in judged and not candidate.satisfied(PROVED, judged)


def _without(folder, step):
    edited(folder / "record.json", lambda record: record["steps"].pop(step))


#: Checks that did not go through. The verdict is still there, but nothing rests on it.
UNSUPPORTED = {
    "no check without packages": (PROVED, lambda f: _without(f, "recheck without packages"), "there was no recheck without packages"),
    "a check that rejects": (PROVED, lambda f: (f / "recheck without packages.log").write_text("REJECTED: 1 problem\n"), "did not accept every query"),
    "a check of fewer questions": (
        PROVED,
        lambda f: (f / "recheck from the programs.log").write_text((f / "recheck from the programs.log").read_text().replace("108 of 108", "107 of 107")),
        "did not accept every query",
    ),
    "a check that failed": (PROVED, lambda f: _step(f, "recheck from the programs", **{"exit status": 1}), "has exit status 1"),
    "programs that nobody read again": (
        PROVED,
        lambda f: (f / "recheck from the programs.log").write_text(
            (f / "recheck from the programs.log").read_text().replace("lifted again and gave the same semantics", "")
        ),
        "the programs were not lifted again",
    ),
    "a difference without a replay": (REFUTED, lambda f: _without(f, "replay"), "the replay did not reproduce"),
    "a replay that shows nothing": (REFUTED, lambda f: (f / "replay.log").write_text("both sides agree\n"), "the replay did not reproduce"),
    "a difference that no engine confirms": (
        REFUTED,
        lambda f: (f / "recheck from the programs.log").write_text(
            (f / "recheck from the programs.log").read_text().replace("confirmed on both sides", "open")
        ),
        "did not confirm the difference",
    ),
    "a confirmation without an engine": (REFUTED, lambda f: _step(f, "recheck without packages", **{"exit status": 0}), "claims to have confirmed"),
}  # fmt: skip


@pytest.mark.parametrize("name", UNSUPPORTED)
def test_a_verdict_counts_only_with_every_check(copy, name):
    case, damage, words = UNSUPPORTED[name]
    folder = copy(case)
    damage(folder)
    seal(folder)
    judged = candidate.judge(folder)
    assert judged["state"] == candidate.FINISHED and any(words in problem for problem in judged["problems"]), judged
    assert not candidate.satisfied(case, judged)


def test_the_right_answer_to_another_question_is_not_enough(attempts):
    """A proof does not help a comparison that has to come out different, and the other way round."""
    proved, refuted = (candidate.judge(attempts[name]) for name in (PROVED, REFUTED))
    assert not candidate.satisfied(REFUTED, proved) and not candidate.satisfied(PROVED, refuted)


# ---------------------------------------------------------- how a run can end

ENDINGS = {
    "timed_out": ({"stopped at the limit": True, "exit status": -signal.SIGKILL}, ""),
    "out_of_memory": ({"exit status": -signal.SIGKILL}, ""),
    "crashed": ({"exit status": -signal.SIGSEGV}, ""),
    "blocked_before_start": ({"exit status": candidate.ERROR_STATUS}, "error: cannot read x: No such file or directory\n"),
}


@pytest.mark.parametrize("state", ENDINGS)
def test_a_run_that_gave_no_verdict_says_how_it_ended(copy, state):
    """Whatever evidence lies there, nothing is read from it."""
    folder = copy(PROVED)
    changes, log = ENDINGS[state]
    _step(folder, "verify", **changes)
    (folder / "verify.log").write_text(log)
    seal(folder)
    judged = candidate.judge(folder)
    assert judged["state"] == state and "verdict" not in judged and not candidate.satisfied(PROVED, judged)


@pytest.mark.parametrize(("log", "state"), [("Traceback (most recent call last):\nKeyError: 'a'\n", "crashed"), ("Traceback:\nMemoryError\n", "out_of_memory")])
def test_an_exception_is_told_from_a_wrong_case(copy, log, state):
    folder = copy(PROVED)
    _step(folder, "verify", **{"exit status": candidate.ERROR_STATUS})
    (folder / "verify.log").write_text(log)
    seal(folder)
    assert candidate.judge(folder)["state"] == state


# ------------------------------------------------------------------ the plan


def ending(state, verdict=None, problems=()):
    return {"state": state, "reason": "", **({"verdict": verdict, "problems": list(problems)} if verdict else {})}


@pytest.mark.parametrize(
    ("endings", "tried"),
    [
        ([ending("finished", EQUIVALENT)], 1),
        # A wrong answer is an answer. Nobody may try again until a better one comes.
        ([ending("finished", DIFFERENT), ending("finished", EQUIVALENT)], 1),
        ([ending("finished", EQUIVALENT, ["the recheck did not accept"]), ending("finished", EQUIVALENT)], 1),
        ([ending("finished", UNDECIDED), ending("finished", EQUIVALENT)], 2),
        ([ending("timed_out"), ending("finished", EQUIVALENT)], 2),
        ([ending("out_of_memory"), ending("timed_out")], 2),
        ([ending("crashed"), ending("finished", EQUIVALENT)], 1),
        ([ending("blocked_before_start"), ending("finished", EQUIVALENT)], 1),
        ([ending("invalid_evidence"), ending("finished", EQUIVALENT)], 1),
    ],
)
def test_the_plan_decides_about_a_second_attempt(monkeypatch, endings, tried):
    used = []
    monkeypatch.setattr(candidate, "attempt", lambda name, budget, series, work, say: used.append(budget.profile))
    monkeypatch.setattr(candidate, "judge", lambda _: endings[len(used) - 1])
    assert candidate.run(PROVED, "test", say=lambda _: None) == endings[tried - 1]
    assert used == ["standard", "long"][:tried]


def test_the_budgets_grow():
    small, large = candidate.budgets()
    assert small.query_seconds < large.query_seconds and small.seconds < large.seconds


# ----------------------------------------------------------- the command line


@pytest.mark.parametrize(
    ("arguments", "words"),
    [
        (["run", "s999-gcc"], "there is no comparison 's999-gcc'"),
        (["run", "s000-gcc", "--variant", "nothing"], "s000-gcc has no variant 'nothing', only wrong-lane"),
        (["run", "strlen", "--variant", "wrong-lane"], "strlen has no variant 'wrong-lane', only the original"),
    ],
)
def test_a_name_that_nobody_defined_is_refused(monkeypatch, capsys, arguments, words):
    monkeypatch.setattr(candidate, "attempt", lambda *_: pytest.fail("this must not run"))
    monkeypatch.setattr("sys.argv", ["candidate.py", *arguments])
    assert candidate.main() == 3 and words in capsys.readouterr().err


@pytest.mark.parametrize(("good", "status"), [({"paper_example", "strlen"}, 0), ({"strlen"}, 1)])
def test_a_batch_fails_unless_every_case_comes_out_as_expected(monkeypatch, capsys, good, status):
    monkeypatch.setattr(candidate, "run", lambda name, series, say: ending("finished", EQUIVALENT if name in good else UNDECIDED))
    monkeypatch.setattr("sys.argv", ["candidate.py", "run", "paper_example", "strlen"])
    assert candidate.main() == status
    said = capsys.readouterr().out
    assert f"{len(good)} of 2 as expected" in said and ("paper_example is open" in said) == (status == 1)


def test_only_todays_code_settles_a_case(attempts, monkeypatch):
    work = attempts[PROVED].parents[1]
    assert set(candidate.settled("test", work)) == {PROVED, REFUTED} and candidate.settled("main", work) == {}
    monkeypatch.setattr(candidate, "source_digest", lambda: "0" * 64)
    assert candidate.settled("test", work) == {}
