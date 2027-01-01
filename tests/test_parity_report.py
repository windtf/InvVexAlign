"""The report says what the records say, and tells a run that is missing from one that failed."""

import json
import os
import re

import candidate
import checker
import contracts
import judge
import pytest
import report
import series

import cases

REAL = checker.ledger()
SERIES = candidate.PLAN["series"]
FROZEN = series.now(SERIES)


@pytest.fixture(autouse=True)
def read_once(monkeypatch):
    """Judging every run of the authors' checker takes seconds, and the files do not change between two tests."""
    monkeypatch.setattr(checker, "ledger", lambda: REAL)
    monkeypatch.setattr(candidate, "AT_ONCE", max(candidate.AT_ONCE, min(16, (os.cpu_count() or 1) // 3)))


@pytest.fixture
def ledger(monkeypatch):
    """Lets a test decide what the ledger of the authors' checker holds."""

    def use(rows):
        monkeypatch.setattr(checker, "ledger", lambda: {"schema": 1, "summary": checker.summary(rows), "attempts": rows})
        return report.data()

    return use


@pytest.fixture
def standing(monkeypatch):
    """Lets a test decide what the judge says about the runs of today's tool."""

    def use(*rows):
        answers = {}
        for row in rows:
            answers.setdefault(row["comparison"], []).append((row["attempt"], row["budget"], row))
        decisions = {name: candidate.decision(name, FROZEN, answers.get(name, [])) for name in series.entries(FROZEN)}
        head = {"series": SERIES, "requested": FROZEN["requested"], "published in": None, "checked by": None, "problems": []}
        monkeypatch.setattr(report, "series_now", lambda: {**head, "attempts": list(rows), "decisions": decisions})
        return report.data()

    return use


def a_run(name, verdict=None, number=1, **facts):
    """A run of today's tool as the judge describes it."""
    claims = {"claims": ["equivalence", "safety", "termination"] if verdict == "EQUIVALENT" else [], "open": {}}
    answer = {"state": "finished", "verdict": verdict, "reason": "", **claims, "assistance": "automatic", "obligations": 80} if verdict else {}
    answer |= {"abstract operations": []} if verdict else {}
    answer |= {"authors' claim": "follows"} if verdict == "EQUIVALENT" else {}
    used = {"wall seconds": 12.2}
    return {"attempt": f"2027010{number}T000000Z-{name}-m3", "comparison": name, "budget": "standard", "used": used, **answer, **facts}


def today(page, name):
    """What the page says about today's tool in the row of a comparison: its answer, and the two claims besides."""
    (line,) = re.findall(rf"^\| {re.escape(name)}(?: \\\*)? \|.*\|$", page, re.MULTILINE)
    return [cell.strip() for cell in line.strip("|").split("|")][4:]


def main_run(name, **facts):
    """The real run of the running example, passed off as one of another case."""
    row = next(r for r in REAL["attempts"] if r["case"] == "paper_example" and r["series"] == "main")
    fresh = {**row, "case": name, "attempt": f"20270101T000000Z-{name}-main", "inputs": checker.digests(name), **facts}
    return {key: value for key, value in fresh.items() if value is not None}


def test_every_comparison_has_one_row_with_the_same_facts_on_the_page():
    found = report.data()
    page = report.page(found)
    assert [row["id"] for row in found["rows"]] == contracts.names()
    for row in found["rows"]:
        (line,) = re.findall(rf"^\| {re.escape(row['id'])}(?: \\\*)? \|.*$", page, re.MULTILINE)
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        assert cells[1] == row["paper"]
        assert cells[2].startswith("proved") == (row["reference"].get("answer") == "equivalent")
        assert (cells[2] == "not run yet") == (row["reference"]["state"] == "not_run")
        assert cells[3] == {"EQUIVALENT": "proved under the old contract"}.get(row["before"]["outcome"], cells[3])
        assert (cells[3] == "proved") == (row["id"] in found["before"]["proved"])


def test_help_purpose_and_meaning_are_facts_of_their_own():
    """Whether the search had help, whether the contract is the authors' or stands in for it, and which operations have no meaning in the proof."""
    rows = {row["id"]: row for row in report.data()["rows"]}
    assert {row["now"]["assistance"] for row in rows.values()} == {"automatic"}
    assert {row["contract"]["profile"] for row in rows.values()} == {"historical"}
    floats = ["int32-to-float32", "x86.add32", "x86.float32-to-int32", "x86.mul32"]
    assert {name: row["now"]["abstract operations"] for name, row in rows.items() if row["now"]["abstract operations"]} == {
        "s452-gcc": floats,
        "s452-llvm": floats,
    }


def test_only_the_59_comparisons_enter_a_score(standing):
    """The variants and the further cases have tables of their own. A run of one of them, or of something that nobody defined, changes no number."""
    others = [a_run("s000-gcc-wrong-lane", "DIFFERENT"), a_run("vdotr-gcc-sum", "EQUIVALENT"), a_run("mix-words-lanes", "EQUIVALENT")]
    others.append(a_run("an-example-of-our-own", "EQUIVALENT"))
    before, after = standing(), standing(*others)
    assert {row["comparison"] for row in others} & set(contracts.names()) == set()
    assert [run["comparison"] for run in after["runs"]] == [row["comparison"] for row in others]
    # What is still to do is no score. It can get shorter, because the series asks for the variants and the further cases as well.
    todo = {"before": set(before["now"].pop("unsettled")), "after": set(after["now"].pop("unsettled"))}
    assert todo["before"] - todo["after"] == {row["comparison"] for row in others[:-1]} and todo["after"] <= todo["before"]
    for part in ("now", "gates", "rows", "before", "reference"):
        assert after[part] == before[part], part
    assert after["variants"].keys() == set(contracts.variants()) and after["variants"] != before["variants"]
    assert after["further"].keys() == cases.FURTHER.keys() and after["further"] != before["further"]


def test_nothing_attempted_is_not_the_same_as_nothing_proved(ledger):
    found = ledger([])
    assert found["reference"] == {"attempted": 0, "proved": [], "pending": contracts.names()}
    assert "0 of 59 attempted, 0 proved, 59 pending" in report.page(found) and "How the other" not in report.page(found)
    failed = ledger([main_run("s000-gcc", state="timed_out", answer=None)])
    assert failed["reference"] == {"attempted": 1, "proved": [], "pending": [name for name in contracts.names() if name != "s000-gcc"]}
    assert "1 of 59 attempted, 0 proved, 58 pending.\n  How the other 1 ended: *no answer in time* 1.\n" in report.page(failed)
    assert "| s000-gcc \\* | proved | no answer in time, 9 s |" in report.page(failed)


@pytest.mark.parametrize("facts", [{"state": "invalid_evidence"}, {"state": "blocked_before_start"}, {"series": "larger"}, {"state": "interrupted"}])
def test_a_run_that_does_not_count_leaves_the_cell_pending_and_stays_visible(ledger, facts):
    row = main_run("s000-gcc", **facts)
    found = ledger([row])
    assert "s000-gcc" in found["reference"]["pending"]
    (cell,) = [entry for entry in found["rows"] if entry["id"] == "s000-gcc"]
    assert cell["reference"] == report.NOT_RUN
    assert cell["reference attempts"] == [row["attempt"]]
    assert f"`{row['attempt']}`" in report.page(found)


def test_without_a_run_of_the_present_tool_the_page_says_so(standing):
    found = standing()
    none = {"shown": [], "open": {}}
    now = {"series": SERIES, "attempted": 0, "proved": [], "pending": contracts.names()}
    now |= {"besides": {"safety": none, "termination": none}, "abstract": {}}
    assert {key: found["now"][key] for key in now} == now and found["now"]["unsettled"] == [*contracts.names(), *contracts.variants(), *cases.FURTHER]
    page = report.page(found)
    assert "**InvVexAlign now:** 0 of 59 attempted, 0 proved, 59 pending." in page and "There is no run yet." in page
    assert all(row["now"] == report.NOT_RUN and row["now attempts"] == [] for row in found["rows"])


def test_the_page_names_every_run_that_counts_and_gives_a_reason_for_every_other(standing, monkeypatch, capsys, tmp_path):
    found = standing(
        a_run("s000-gcc", state="timed_out", reason="stopped after 900 seconds"),
        a_run("s000-gcc", "EQUIVALENT", 2),
        a_run("s000-gcc-wrong-lane", "DIFFERENT"),
        a_run("strlen", state="invalid_evidence", reason="the evidence has no manifest"),
        a_run("s112-gcc", "UNKNOWN", reason="the solver gave up"),
        a_run("s112-llvm", "EQUIVALENT", assistance="assisted"),
        a_run("s121-gcc", state="unchecked", reason="it was judged by other rules than today's"),
    )
    assert found["now"]["attempted"] == 5 and found["now"]["proved"] == ["s000-gcc"] and len(found["now"]["pending"]) == 54
    why = {run["attempt"]: run["why not"] for run in found["runs"]}
    assert why == {
        "20270101T000000Z-s000-gcc-m3": "timed_out: stopped after 900 seconds",
        "20270102T000000Z-s000-gcc-m3": "",
        "20270101T000000Z-s000-gcc-wrong-lane-m3": "",
        "20270101T000000Z-strlen-m3": "invalid_evidence: the evidence has no manifest",
        "20270101T000000Z-s112-gcc-m3": "UNKNOWN: the solver gave up",
        "20270101T000000Z-s112-llvm-m3": "the search was assisted",
        "20270101T000000Z-s121-gcc-m3": "unchecked: it was judged by other rules than today's",
    }
    page = report.page(found)
    assert "**InvVexAlign now:** 5 of 59 attempted, 1 proved, 54 pending." in page
    assert "Proofs that count: `s000-gcc`." in page and "confirmed on both programs: `s000-gcc-wrong-lane`." in page
    for run, reason in why.items():
        (line,) = re.findall(rf"^\| `{run}` \|.*$", page, re.MULTILINE)
        assert line.endswith(f"| {reason or 'yes'} |")
    cells = {name: today(page, name) for name in ("s000-gcc", "strlen", "s112-gcc", "aplas17")}
    assert cells["s000-gcc"] == ["proved, 12 s", "yes", "yes"] and cells["aplas17"] == ["not run yet", "", ""]
    assert cells["strlen"] == ["does not count: invalid_evidence: the evidence has no manifest", "", ""]
    # The command says the same.
    monkeypatch.setattr(report, "PAGE", tmp_path / "page")
    monkeypatch.setattr(report, "DATA", tmp_path / "data")
    monkeypatch.setattr("sys.argv", ["report.py"])
    assert report.main() == 0
    said = capsys.readouterr().out
    assert "report: 20270102T000000Z-s000-gcc-m3 counts: EQUIVALENT" in said
    assert "report: 20270101T000000Z-strlen-m3 does not count. invalid_evidence: the evidence has no manifest" in said


def test_a_gap_in_another_claim_is_shown_next_to_the_proof_and_not_in_place_of_it(standing):
    """The results of `strlen` are equal, but the proof does not show that the functions stay in the memory of their string."""
    gap = {"claims": ["equivalence", "termination"], "open": {"safety": 27}}
    found = standing(a_run("strlen", "EQUIVALENT", **gap), a_run("s000-gcc", "EQUIVALENT"), a_run("s112-gcc", "UNKNOWN", reason="the solver gave up"))
    assert found["now"]["proved"] == ["strlen", "s000-gcc"]
    assert found["now"]["besides"] == {"safety": {"shown": ["s000-gcc"], "open": {"strlen": 27}}, "termination": {"shown": ["strlen", "s000-gcc"], "open": {}}}
    page = report.page(found)
    assert today(page, "strlen") == ["proved, 12 s", "open: 27", "yes"] and today(page, "s000-gcc") == ["proved, 12 s", "yes", "yes"]
    assert today(page, "s112-gcc")[1:] == ["", ""]
    assert "In 1 of these proofs, both functions also stay in the memory of their contract. This is open for `strlen`." in page
    assert "In 2 of these proofs, both functions also always return.\n" in page


def test_an_attempt_without_a_proof_is_not_a_pending_comparison(standing):
    """No attempt, attempts without a proof, and proofs that nobody could check are three different things."""
    failed = standing(a_run("s000-gcc", state="timed_out", reason="stopped after 7200 seconds"))
    assert (failed["now"]["attempted"], failed["now"]["proved"], len(failed["now"]["pending"])) == (1, [], 58)
    assert failed["gates"]["C"]["attempted, not proved"] == ["s000-gcc"] and len(failed["gates"]["C"]["pending"]) == 58
    assert "58 of 59 comparisons have not been run, 1 of 59 have been run without a proof that counts" in report.page(failed)


def test_two_answers_that_contradict_each_other_are_both_shown(standing):
    found = standing(a_run("s000-gcc", "EQUIVALENT"), a_run("s000-gcc", "DIFFERENT", 2))
    assert found["now"]["proved"] == [] and [run["counts"] for run in found["runs"]] == [False, False]
    first, second = (run["attempt"] for run in found["runs"])
    assert found["runs"][0]["why not"] == f"two attempts contradict each other: {first} and {second}"


def test_a_run_that_no_ledger_has_keeps_the_report_from_being_written(monkeypatch, capsys):
    """A page about it could be written only here, and it would say less anywhere else."""
    row = {**a_run("s000-gcc", "EQUIVALENT"), "on record": False}
    standing = {"series": "m3", "attempts": [row], "decisions": {}}
    monkeypatch.setattr(report, "series_now", lambda: report._complete(standing))
    monkeypatch.setattr("sys.argv", ["report.py"])
    before = {path: path.read_bytes() for path in (report.PAGE, report.DATA)}
    assert report.main() == 1 and {path: path.read_bytes() for path in before} == before
    said = capsys.readouterr().err
    assert said.startswith(f"report: nothing was written. {row['attempt']} is on this machine and in no ledger.")
    assert report._complete({**standing, "attempts": [{**row, "on record": True}, {**row, "state": candidate.MISSING}]})


def test_the_unsettled_comparisons_are_the_ones_that_pending_would_run(standing):
    """Both ask for the decision, so a run that does not count leaves its comparison unsettled. It is no longer pending, because it was tried."""
    found = standing(a_run("s000-gcc", "EQUIVALENT"), a_run("strlen", state="timed_out", reason="stopped after 900 seconds"))
    assert "strlen" in found["now"]["unsettled"] and "strlen" not in found["now"]["pending"]
    assert len(found["now"]["unsettled"]) == 58 + len(contracts.variants()) + len(cases.FURTHER) and "s000-gcc" not in found["now"]["unsettled"]


def test_the_comparisons_beyond_the_59_have_a_table_with_the_answer_that_each_one_needs(standing):
    """An UNKNOWN can be right. Then it says so, and it needs its reason. The others are open, or say why their run does not count."""
    right, wrong, again = "a load is outside the public region", "no alignment was found", {judge.AGAIN: judge.SAME}
    found = standing(
        a_run("strlen-strict", "EQUIVALENT"),
        a_run("mix-words-lanes-wrong-arm", "DIFFERENT"),
        a_run("strlen-strict-any-address", "UNKNOWN", reason=right, **again),
        a_run("strlen-strict-no-padding", "UNKNOWN", reason=wrong, **again),
    )
    page = report.page(found)
    table = page.partition("## Beyond the 59\n")[2].partition("\n## ")[0]
    assert f"These {len(cases.FURTHER)} comparisons are not in the paper" in table and "3 of them have a run with the right answer." in table
    cells = [[cell.strip() for cell in line.strip("|").split("|")] for line in table.splitlines() if line.startswith("| ")]
    rows = {name: rest for name, *rest in cells[2:]}
    assert rows["strlen-strict"] == ["4.3-strlen, 6.3-strlen, N04", "`EQUIVALENT`", "proved, 12 s"]
    assert rows["mix-words-lanes-wrong-arm"] == ["E02", "`DIFFERENT`", "different, 12 s"]
    assert rows["strlen-strict-any-address"][1:] == ["`UNKNOWN`", "unknown, as it should be, 12 s"]
    assert rows["strlen-strict-no-padding"][1:] == ["`UNKNOWN`", f"does not count: UNKNOWN: {wrong}"]
    assert rows["dot-words-lanes"][1:] == ["`EQUIVALENT`", "not run yet"] and len(rows) == len(cases.FURTHER)
    assert "Proofs that count: `strlen-strict`." in page and "confirmed on both programs: `mix-words-lanes-wrong-arm`." in page


def test_the_page_shows_the_runs_of_earlier_versions_apart():
    """What a run said then, and what a check by today's rules found, stand next to each other. No table counts them."""
    found = report.data()
    page = report.page(found)
    assert [one["series"] for one in found["archive"]] == [name for name in candidate.history.names() if name != found["now"]["series"]]
    for one in found["archive"]:
        assert one["problems"] == [] and f"**`{one['series']}`**, run by commit " in page and f"published in {one['published in'][:12]}" in page
        for run in one["runs"]:
            (line,) = re.findall(rf"^\| `{run['attempt']}` \|.*$", page, re.MULTILINE)
            assert run["its run said"]["verdict"] in line and run["attempt"] not in {mine["attempt"] for mine in found["runs"]}


def test_the_page_names_every_version_that_checked_an_old_series():
    versions = [{"commit": letter * 64, "changed since": False, "python": "3.12.3", "packages": {}} for letter in "ab"]
    one = {"checked by": {"rules sha256": "d" * 64, "versions": versions}, "runs": [{"checked": "2026-12-30T01:02:03+00:00"}, {}]}
    assert report._checked_by(one) == "Checked again on 2026-12-30 by commit aaaaaaaaaaaa and bbbbbbbbbbbb, with the rules dddddddddddd."
    for nobody in (None, {**one["checked by"], "versions": []}):
        assert report._checked_by({**one, "checked by": nobody}) == "Nobody has checked it by today's rules yet."


def test_the_old_proof_counts_under_its_old_contract_only():
    """The theorem is about every buffer below 2^60. The old contract keeps the buffer away from the image of the program."""
    found = report.data()
    assert found["before"] == {"proved": [], "proved under the old contract": ["paper_example"]}
    scope = report._load("baseline/before.json")["cases"]["paper_example"]["scope"]
    assert scope["because"] == ["L: buffer is disjoint from the code image", "R: buffer is disjoint from the code image"]
    base, length = scope["leaves out"]["B"], scope["leaves out"]["N"]
    # What it leaves out is an input of the theorem, and lies in data that the program may write.
    assert contracts.contract("paper_example").assume == "t_%rsi<268435455&t_%rdi<1152921504606846975"
    assert length < 268435455 and base < 1152921504606846975
    image = report._load("manifest.json")["images"][contracts.contract("paper_example").left.image]
    assert any(
        int(part["address"], 16) <= base and base + 4 * length <= int(part["address"], 16) + part["size"] and part["permissions"] == "rw"
        for part in image["segments"]
    )
    assert "**InvVexAlign before this work:** proved 0 of these theorems. It proved `paper_example` under its old contract," in report.page(found)
    # Without the mark, the same record is a proof of the theorem.
    whole = {**found["rows"][0], "before": {"outcome": "EQUIVALENT", "reason": ""}}
    assert report.proved(whole, "before")
    assert not report.proved(found["rows"][0], "before")


def test_a_crash_next_to_the_limit_is_not_reported_as_the_limit():
    page = report.page(report.data())
    assert "| s000-gcc \\* | proved | crashed close to its memory limit, 9 min |" in page
    assert "| s121-gcc \\* | proved | out of memory, 6 min |" in page


def test_the_page_says_which_contract_a_launch_was_made_for(ledger):
    found = ledger([main_run("paper_example"), {k: v for k, v in main_run("strlen").items() if k not in ("contract today", "reworded since")}])
    page = " ".join(report.page(found).split())
    assert "Of these launches, 1 name version 1 of the contracts. Today's is version 2." in page
    assert "The two differ in what they say about addresses. The rule about addresses was wrong." in page
    assert found["launches"][0]["reworded since"] == ["addresses"]


def test_an_answer_to_another_question_is_never_shown_as_the_answer():
    for row in report.data()["rows"]:
        if row["before"]["outcome"] != "EQUIVALENT":
            assert row["before"]["outcome"] == "contract_unrepresentable"
            assert report._before(row).startswith("cannot state it: ")


def test_a_stale_file_is_noticed(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "texts", lambda: {report.PAGE: report.PAGE.read_text(), report.DATA: json.dumps({"schema": 2})})
    assert report.stale() == ["parity/report.json"]


def test_the_report_is_up_to_date():
    """This judges every published run once more, so it takes minutes."""
    import difflib

    written = report.texts()
    old = report.stale(written)
    if old:
        found = json.loads(written[report.DATA])
        details = [f"now.problems={found['now']['problems'][:5]}"]
        for path, text in written.items():
            if not path.exists() or path.read_text() != text:
                diff = list(difflib.unified_diff((path.read_text() if path.exists() else "").splitlines(), text.splitlines(), n=1))
                details.append(f"--- {path.name} ---\n" + "\n".join(diff[:30]))
        pytest.fail(f"stale report files {old}:\n" + "\n".join(details))
