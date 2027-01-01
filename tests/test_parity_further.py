"""The comparisons beyond the 59: a strict contract for the string lengths, and loops with vectors on both processors.

They go through the same series, the same runner and the same judge as the 59. Nobody else has published an answer to
them, so further.toml says which one is right. The tool sees neither that table nor the answer, and no score of the 59
knows them.
"""

import json
import pathlib
import re

import acceptance
import candidate
import contracts
import history
import judge
import pytest
import series
import strict
import wider
from candidate import Places
from disposable import fit

import cases
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED

FROZEN = series.now(series.TRIAL)
#: Where a function can read outside its memory, there is nothing to prove and nothing to refute.
OUTSIDE = "strlen-strict-any-address"
#: One function adds its lanes with "phaddd %xmm0, %xmm0", and there Unicorn takes the wrong ones.
SAME_REGISTER_TWICE = "dot-lanes-lanes-again-wrong-x86"
#: What each case with the strict contract is about, as an answer. test_parity_strlen.py shows that these answers are right.
STRICT = {
    "strlen-strict": EQUIVALENT,
    "strlen-strict-one-short": DIFFERENT,
    "strlen-strict-skipped-zero": DIFFERENT,
    OUTSIDE: UNDECIDED,
    "strlen-strict-no-padding": UNDECIDED,
}
#: One comparison for each answer. The others run for the record.
SMALL = {"strlen-strict": EQUIVALENT, "mix-lanes-lanes-wrong-x86": DIFFERENT, OUTSIDE: UNDECIDED}


def finished(verdict, reason="", assistance=series.AUTOMATIC, again=judge.SAME):
    said = {"state": judge.FINISHED, "verdict": verdict, "reason": reason, "assistance": assistance, "claims": [], "open": {}, "obligations": 1}
    return said | ({judge.AGAIN: again} if verdict == UNDECIDED and again else {})


# -------------------------------------------------------- the table and the record


def test_the_table_has_every_case_that_the_scripts_write_and_its_answer():
    assert STRICT.keys() == strict.WANTED.keys()
    wanted = {f"strict/{name}.toml": verdict for name, verdict in STRICT.items()}
    wanted |= {f"wider/{name}.toml": DIFFERENT if wrong else EQUIVALENT for name, *_, wrong in wider.names()}
    assert {row["file"]: row["verdict"] for row in cases.FURTHER.values()} == wanted and len(wanted) == 25
    assert all(cases.path(name) == cases.HERE / row["file"] and cases.path(name).stem == name for name, row in cases.FURTHER.items())
    assert {name: cases.needs(name) for name in SMALL} == SMALL
    assert cases.path("s000-gcc") == cases.CASES / "s000-gcc.toml" and cases.needs("s000-gcc-wrong-lane") == DIFFERENT


def test_no_case_file_says_anything_about_its_answer():
    for name in cases.FURTHER:
        assert not re.search(r"EQUIVALENT|DIFFERENT|UNKNOWN|align(ment)?\s*=\s*\"|invariant|ratio", cases.path(name).read_text()), name


def test_every_case_stands_for_a_condition_of_the_contract():
    known = acceptance.conditions()
    assert {one for row in cases.FURTHER.values() for one in row["for"]} <= known.keys()
    for name, _, left, library, _ in wider.names():
        assert cases.FURTHER[name]["for"] == ["E02" if left == "words" else "E03", *([] if library == "lanes" else ["E04"])], name


def test_an_unknown_answer_needs_its_reason_and_no_other_answer_has_one():
    assert all(bool(row.get("because")) == (row["verdict"] == UNDECIDED) for row in cases.FURTHER.values())


def test_they_are_on_record_next_to_the_59_and_none_is_one_of_them():
    further, paper = FROZEN["further"], FROZEN["comparisons"]
    assert further.keys() == cases.FURTHER.keys() and not further.keys() & paper.keys()
    assert series.entries(FROZEN) == {**paper, **further} and series.members(["paper", "variants", "further"]) == FROZEN["requested"] == [*paper, *further]
    assert all(entry["case file"]["sha256"] == series.sha256(cases.path(name).read_bytes()) for name, entry in further.items())
    assert all(entry["assistance"] == series.AUTOMATIC and not entry["exceptions"] and not judge.barred(entry) for entry in further.values())
    assert {name for name, entry in series.entries(FROZEN).items() if judge.of_the_authors(entry)} == {*contracts.names()}


def test_an_earlier_series_has_none_of_them():
    old = series.frozen("m4c")
    assert "further" not in old and series.entries(old) == old["comparisons"]


# ------------------------------------------------------------- what counts


@pytest.mark.parametrize(
    ("name", "answer", "why"),
    [
        (OUTSIDE, finished(UNDECIDED, "a load is outside the public region"), ""),
        (OUTSIDE, finished(UNDECIDED, "no alignment was found"), "UNKNOWN: no alignment was found"),
        (OUTSIDE, finished(UNDECIDED, "a load is outside the public region", again=""), "nobody has asked the tool again"),
        (OUTSIDE, finished(UNDECIDED, "a load is outside the public region", again="today the tool says EQUIVALENT"), "today the tool says EQUIVALENT"),
        (OUTSIDE, {"state": "timed_out", "reason": "outside the public region"}, "timed_out: outside the public region"),
        ("strlen-strict", finished(UNDECIDED, "a load is outside the public region"), "UNKNOWN: a load is outside the public region"),
        ("strlen-strict", finished(EQUIVALENT), ""),
        ("strlen-strict", finished(EQUIVALENT, assistance=series.ASSISTED), "the search was assisted"),
        ("s000-gcc", finished(UNDECIDED, "outside the public region"), "UNKNOWN: outside the public region"),
    ],
)
def test_unknown_counts_only_where_it_is_right_and_only_for_its_reason(name, answer, why):
    found = candidate.decision(name, FROZEN, [("1", "standard", answer)])
    assert found == {"counts": None if why else "1", "why": why, "excluded": {"1": why} if why else {}}


RIGHT = finished(UNDECIDED, "a load is outside the public region")


def says(verdict):
    """Each way in which an attempt can have come to a verdict: it holds today, a run once said so and nobody can check it now, or an earlier check found it."""
    return {
        "finished": finished(verdict, "all 278 obligations hold"),
        "reported": {"state": judge.UNCHECKED, "reason": "nobody has checked it by today's rules", "reported": verdict},
        "once recorded": {**RIGHT, "once recorded": verdict},
    }


@pytest.mark.parametrize("budgets", [("standard", "standard"), ("standard", "long"), ("long", "standard")], ids=" then ".join)
@pytest.mark.parametrize("way", says(EQUIVALENT))
@pytest.mark.parametrize("verdict", [EQUIVALENT, DIFFERENT])
@pytest.mark.parametrize("name", [name for name, answer in STRICT.items() if answer == UNDECIDED])
def test_one_false_verdict_blocks_a_comparison_that_has_no_answer(name, verdict, way, budgets):
    """The later attempt is right, and would count alone. But a tool that has once given a verdict here has been wrong."""
    first, later = budgets
    assert candidate.decision(name, FROZEN, [("2", later, RIGHT)]) == {"counts": "2", "why": "", "excluded": {}}
    found = candidate.decision(name, FROZEN, [("1", first, says(verdict)[way]), ("2", later, RIGHT)])
    assert (found["counts"], found["why"]) == (None, f"{candidate.FALSE_VERDICT}: 1 came to {verdict}")
    assert "2" not in found["excluded"]


@pytest.mark.parametrize(
    "checks",
    [[(1, EQUIVALENT)], [(1, EQUIVALENT), (2, UNDECIDED)], [(1, UNDECIDED), (3, EQUIVALENT)]],
    ids=["the last check", "a check that a later one corrects", "a check behind a missing file"],
)
def test_a_check_does_not_forget_a_false_verdict(monkeypatch, tmp_path, checks):
    """The evidence shows the right answer today. An earlier check by the same rules has found something else, and that stays."""
    entry = history.Entry("1", OUTSIDE, "standard", row={"state": judge.FINISHED, "verdict": UNDECIDED, "reason": RIGHT["reason"], "pack": {"sha256": "0"}})
    past = history.History("one", FROZEN, [OUTSIDE], False, {"1": entry}, [], ledger={"attempts": []})
    monkeypatch.setattr(candidate, "solver_here", lambda: pathlib.Path("no solver"))
    monkeypatch.setattr(history, "gather", lambda *_: past)
    monkeypatch.setattr(history, "packed", lambda *_: b"")
    monkeypatch.setattr(history, "unpack", lambda *_: tmp_path)
    monkeypatch.setattr(candidate, "_afresh", lambda *_: candidate.Seen(RIGHT, whole=True))
    places = Places(validated=tmp_path)
    for number, verdict in checks:
        row = {**{key: kind() for key, kind in candidate.CHECKED.items()}, "answer": {**RIGHT, "verdict": verdict}, "pack sha256": "0"}
        head = {"frozen sha256": series.digest(FROZEN), "policy sha256": judge.policy(), "checker": {"solver": FROZEN["solver"]}}
        name = f"one-{judge.policy()[:12]}{'' if number == 1 else f'.{number}'}.json"
        (tmp_path / name).write_text(json.dumps({**head, "attempts": {"1": row}}))
    found = candidate.check("one", [OUTSIDE], places, fetch=False, say=lambda _: None)
    why = f"{candidate.FALSE_VERDICT}: 1 came to {EQUIVALENT}"
    assert (found["decisions"][OUTSIDE]["counts"], found["decisions"][OUTSIDE]["why"]) == (None, why)
    assert f"{OUTSIDE} is open, because {why}" in found["problems"]
    stood = candidate.standing("one", places, [OUTSIDE], past)
    assert (stood["decisions"][OUTSIDE]["counts"], stood["decisions"][OUTSIDE]["why"]) == (None, why)


def test_every_false_verdict_is_named_where_there_is_no_answer():
    rows = [("1", "standard", finished(EQUIVALENT)), ("2", "standard", finished(DIFFERENT)), ("3", "long", RIGHT)]
    found = candidate.decision(OUTSIDE, FROZEN, rows)
    assert (found["counts"], found["why"]) == (None, f"{candidate.FALSE_VERDICT}: 1 came to {EQUIVALENT} and 2 came to {DIFFERENT}")


@pytest.mark.parametrize("name", ["strlen-strict", "strlen-strict-one-short"])
def test_where_there_is_an_answer_the_wrong_verdict_never_counts(name):
    """Alone it is the wrong answer, and next to the right one it is a contradiction."""
    right, wrong = (STRICT[name], EQUIVALENT if STRICT[name] == DIFFERENT else DIFFERENT)
    alone = candidate.decision(name, FROZEN, [("1", "standard", finished(wrong, "it says so"))])
    assert (alone["counts"], alone["why"]) == (None, f"{wrong}: it says so")
    both = candidate.decision(name, FROZEN, [("1", "standard", finished(wrong)), ("2", "standard", finished(right))])
    assert (both["counts"], both["why"]) == (None, f"{candidate.CONTRARY}: 1 and 2")


def test_nobody_asks_whether_the_authors_claim_follows_from_such_a_proof():
    """They claim nothing about it. One of the 59 needs that answer."""
    proof = finished(EQUIVALENT)
    assert judge.counts(proof, FROZEN["further"]["strlen-strict"]) and not judge.counts(proof, FROZEN["comparisons"]["strlen"])


@pytest.mark.parametrize(("reason", "budgets"), [("a load is outside the public region", 1), ("no alignment was found", 2)])
def test_a_longer_search_adds_nothing_to_the_right_unknown(monkeypatch, reason, budgets):
    used = []
    monkeypatch.setattr(candidate, "attempt", lambda name, budget, *_: used.append(budget))
    monkeypatch.setattr(candidate, "judged", lambda *_: finished(UNDECIDED, reason))
    candidate.run(OUTSIDE, FROZEN, say=lambda _: None)
    assert used == FROZEN["plan"]["order"][:budgets]


# ---------------------------------------------------------------- the runs


def test_the_command_line_knows_them(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["candidate.py", "run", "--further", "--dry-run", "--series", "trial"])
    assert candidate.main() == 0
    assert re.findall(r"candidate: (\S+) would run", capsys.readouterr().out) == [*cases.FURTHER]
    monkeypatch.setattr("sys.argv", ["candidate.py", "run", "strlen-strict", "--variant", "sum", "--series", "trial"])
    assert candidate.main() == 3 and "there is no comparison 'strlen-strict'" in capsys.readouterr().err


@pytest.mark.parametrize("name", SMALL)
def test_one_of_each_kind_runs_and_is_judged_like_the_59(tmp_path, name):
    places = Places(work=tmp_path)
    folder = candidate.attempt(name, "standard", FROZEN, places, lambda _: None)
    found, entry = candidate.judged(folder, FROZEN, places), FROZEN["further"][name]
    assert (found["state"], found["verdict"], found["assistance"]) == (judge.FINISHED, SMALL[name], series.AUTOMATIC)
    assert judge.counts(found, entry) and judge.CLAIM not in found
    assert candidate.decided([name], FROZEN, places)[name] == {"counts": folder.name, "why": "", "excluded": {}}
    # Only where the right answer is UNKNOWN does the judge need a second run of the tool.
    assert found.get(judge.AGAIN) == (judge.SAME if name == OUTSIDE else None)


@pytest.mark.parametrize("asked", [True, False], ids=["as in the plan", "without this processor"])
def test_this_processor_confirms_what_unicorn_gets_wrong(monkeypatch, tmp_path, asked):
    """A difference needs a run of both functions that has nothing to do with the lifter. The command of the series m5b had no way to get one here."""
    [*command, last] = series.PLAN["commands"]["verify"]
    assert last == "--native"
    monkeypatch.setitem(series.PLAN["commands"], "verify", [*command, last] if asked else command)
    frozen, places = series.now(series.TRIAL), Places(work=tmp_path)
    folder, entry = candidate.attempt(SAME_REGISTER_TWICE, "standard", frozen, places, lambda _: None), frozen["further"][SAME_REGISTER_TWICE]
    found = candidate.judged(folder, frozen, places)
    assert (found["state"], found.get("verdict"), judge.counts(found, entry)) == (judge.FINISHED, DIFFERENT if asked else UNDECIDED, asked)
    if not asked:
        assert "no independent engine has run the left function (unicorn was skipped, unicorn takes the wrong lanes" in found["reason"]
        return
    # The check has asked the engines again. It does not go by what the evidence says about them.
    [check] = (tmp_path / "checks").rglob("from the programs.json")
    replays = [line for line in json.loads(check.read_text())["replays"] if line["independent"]]
    agree = {side: {line["engine"] for line in replays if line["side"] == side and line["result"] == "agrees"} for side in ("left", "right")}
    assert agree == {"left": {"native"}, "right": {"unicorn", "native"}}


def test_a_file_cannot_show_that_the_tool_has_no_answer(monkeypatch, tmp_path):
    """Somebody writes into the evidence what the record wants to read, and makes every digest fit. No check can object to that, but the tool does."""
    monkeypatch.setitem(cases.FURTHER[OUTSIDE], "because", "no alignment was found")
    frozen, places = series.now(series.TRIAL), Places(work=tmp_path)
    folder, entry = candidate.attempt(OUTSIDE, "standard", frozen, places, lambda _: None), frozen["further"][OUTSIDE]
    honest = candidate.judged(folder, frozen, places)
    assert honest["state"] == judge.FINISHED and honest["reason"].startswith("safety failure in ") and not judge.fits(honest, entry)

    result = folder / "bundle" / "result.json"
    result.write_text(json.dumps(json.loads(result.read_text()) | {"reason": "no alignment was found"}))
    fit(folder)
    found = candidate.judged(folder, frozen, places)
    assert (found["state"], found["reason"]) == (judge.FINISHED, "no alignment was found") and judge.fits(found, entry)
    assert found[judge.AGAIN] == f"today the tool says UNKNOWN: {honest['reason']}" and not judge.counts(found, entry)
    assert candidate.decided([OUTSIDE], frozen, places)[OUTSIDE] == {"counts": None, "why": found[judge.AGAIN], "excluded": {folder.name: found[judge.AGAIN]}}


def test_a_tool_that_does_not_come_to_an_end_leaves_the_run_unchecked(tmp_path):
    hasty = FROZEN["plan"]["budgets"]["standard"] | {"seconds": 0.1}
    with pytest.raises(judge.Unfinished, match=r"^the tool ran once more, ended with status -9 and gave no answer: "):
        judge.repeated(OUTSIDE, hasty, FROZEN, tmp_path, str(candidate.solver_here()))
