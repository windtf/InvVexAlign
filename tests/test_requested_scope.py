"""C of the third review: a check passes only if it has looked at an outcome of every comparison that was asked for.

``candidate.py check`` knew every run and named it. But a run of which nothing is left also counted as one, and then there was nothing
to judge and no problem either. So a series whose only run was lost passed: 0 of 1 attempts judged, 0 problems, exit status 0.

The series here are frozen, run and collected in throwaway clones, by the commands that a user types. A run is cut off by killing the
runner right after the launch is on record, and before the verifier starts. C1 to C6 are rows of the review. A lost run stays on
record with its name, and a comparison can be complete without being proved. Nothing from here goes into a score.
"""

import json
import re
import shutil

import disposable
import pytest
from disposable import LEDGERS, LOCAL, ROOT, clone
from records import digest
from test_r12 import DIFFERENCE, PROOF, answers, build, commands, named, report, starts
from test_saved_answers import unanswered

pytest_plugins = ["telling"]

FIXED = "the frozen series and what it asks for, the comparisons, the programs, the solver, the limits, the packed files and the tool"


def launches(made, series):
    """The runs that were started, in their order. Nobody takes one out of this list."""
    log = made.ledger(series).with_suffix(".launches")
    return [json.loads(line)["attempt"] for line in log.read_text().splitlines()] if log.exists() else []


def cut_off(made, series, comparison):
    """Start a run, and kill the runner right after the launch is on record. Then even the unfinished folder goes. The answer is the name of the run."""
    before = launches(made, series)
    done = made.spied("run", *named(comparison), "--series", series, stop="starting verify")
    [new] = [one for one in launches(made, series) if one not in before]
    assert done.status < 0 and (made.root / LOCAL / new).is_dir(), done
    shutil.rmtree(made.root / LOCAL / new)
    assert new not in made.rows(series) and not (made.root / LEDGERS / f"{new}.tar.xz").exists()
    return new


def interrupted(folder):
    """Two series in one clone: ``control``, which is complete, and one that asks for one comparison, whose only run was cut off."""
    source = folder.with_name("control-for-interrupted")
    build(source)
    made = clone(source, folder)
    disposable.freeze(made, "interrupted", [DIFFERENCE])
    cut_off(made, "interrupted", DIFFERENCE)
    made.commit("One launch, and nothing else")


def partly(folder):
    """A proof for one of two comparisons, and only a lost run for the other. The tag ``once`` has one proof, and ``twice`` has two."""
    made = clone(ROOT, folder)
    disposable.freeze(made, "partly", [PROOF, DIFFERENCE])
    lost = cut_off(made, "partly", DIFFERENCE)
    for number, tag in enumerate(("once", "twice")):
        ran = made.candidate("run", PROOF, "--series", "partly")
        assert ran.status == 0, ran
        done = made.candidate("collect", "--series", "partly", "--packs", LEDGERS, *([] if number else ["--lost", lost]))
        assert done.status == 0, done
        made.commit(f"The proof, {tag}")
        made.git("tag", tag)


def retried(folder):
    """The first run is on record as lost. After that the second one has shown the difference."""
    made = clone(ROOT, folder)
    disposable.freeze(made, "retried", [DIFFERENCE])
    lost = cut_off(made, "retried", DIFFERENCE)
    for more in ["--lost", lost], []:
        done = made.candidate("collect", "--series", "retried", "--packs", LEDGERS, *more)
        assert done.status == 0, done
        made.commit("A lost run" if more else "A good one")
        if more:
            ran = made.candidate("run", *named(DIFFERENCE), "--series", "retried", "--pending")
            assert ran.status == 0, ran


def nothing_asked(folder):
    """A series that asks for nothing, and has a good run all the same."""
    made = clone(ROOT, folder)
    disposable.freeze(made, "nothing", [])
    ran = made.candidate("run", *named(DIFFERENCE), "--series", "nothing")
    assert ran.status == 0, ran
    done = made.candidate("collect", "--series", "nothing", "--packs", LEDGERS)
    assert done.status == 0, done
    made.commit("One run that nobody has asked for")


SERIES = {"control": build, "interrupted": interrupted, "partly": partly, "retried": retried, "unanswered": unanswered, "nothing": nothing_asked}


@pytest.fixture
def another(tmp_path_factory, tmp_path):
    """New clones of a series, with everything that was committed and an empty work folder."""
    made = []

    def give(series, *options, commit=None, of=None):
        made.append(clone(of or disposable.shared(tmp_path_factory, series, SERIES[series]), tmp_path / f"clone-{len(made)}", *options))
        if commit:
            made[-1].git("checkout", "--quiet", "--detach", commit)
        return made[-1]

    yield give
    for one in made:
        one.gone()


def looked_at(done):
    """What a check says about each run that it judged, and what it calls a problem."""
    judged = dict(re.findall(r"(?m)^  (\d{8}T\d{6}Z-\S+): (.+)$", done.said))
    lines = [line.removeprefix("candidate: ") for line in done.lines if line.startswith("candidate: ")]
    return judged, lines


def gap(done, series, comparison, *attempts):
    """The line that says which comparison has nothing to show, and why each of its runs does not help."""
    _, lines = looked_at(done)
    found = [line for line in lines if series in line and comparison in line and "no outcome" in line]
    return found[0] if len(found) == 1 and all(one in found[0] for one in attempts) else ""


def asked(tell, known, requested, done, uncovered):
    """The facts that the review wants about a check: what was asked for, what is known, what was judged, and what is missing."""
    judged = {name: looked_at(one)[0] for name, one in done.items()}
    tell(requested=requested, launches=known, judged=judged, uncovered=uncovered, **commands(*done.values()))


# -------------------------------------------------------------------------- C1


def test_c1_a_launch_alone_is_no_outcome(tell, another):
    """The commands of the review, one after the other. Only ``collect --lost`` may succeed, because it says what is true."""
    made = another("interrupted")
    [attempt] = launches(made, "interrupted")
    log = digest(made.ledger("interrupted").with_suffix(".launches"))
    words = ["--series", "interrupted"]
    done = {
        "before the loss is on record": made.candidate("check", *words),
        "the loss": made.candidate("collect", *words, "--lost", attempt),
        "after it": made.candidate("check", *words),
        "written down": made.candidate("check", *words, "--record"),
        "make": made.make("parity-recheck", "SERIES=interrupted"),
    }
    row, known, after = made.rows("interrupted").get(attempt, {}), launches(made, "interrupted"), digest(made.ledger("interrupted").with_suffix(".launches"))
    records = [made.read(path.relative_to(made.root)) for path in (made.root / "parity" / "validated").glob("interrupted-*.json")]
    counted, runs, wrote = report(made)
    started, plan = starts(made, DIFFERENCE, "--series", "interrupted")
    tell(row="C1", changed=f"the runner was killed when {attempt} started, and nothing is left of that run", fixed=FIXED)
    asked(tell, known, [DIFFERENCE], done | {"the report": wrote, "the next run": plan}, {DIFFERENCE: [attempt]})
    tell(expected="exit status 1, 0, 1, 1 and another one than 0 from make. No credit, and the next run starts", control="test_c6_a_complete_series_passes")
    tell(selected=sorted(counted), launched=started, evidence={"ledger row": row, "record of the check": [one.get("without an outcome") for one in records]})
    assert {name: one.status for name, one in done.items() if name != "make"} == {
        "before the loss is on record": 1, "the loss": 0, "after it": 1, "written down": 1
    }, done["after it"].said  # fmt: skip
    assert done["make"].status != 0, done["make"].said
    # The run keeps its name, and the list of the launches is as it was.
    assert row["state"] == "lost" and known == [attempt] and after == log
    for name in ("after it", "written down", "make"):
        assert "lost" in gap(done[name], "interrupted", DIFFERENCE, attempt), done[name].said
    assert [list(one["without an outcome"]) for one in records] == [[DIFFERENCE]] and attempt in records[0]["without an outcome"][DIFFERENCE]
    assert counted == set() and started and "lost" in runs[attempt]["why not"]


def test_c1_a_complete_series_does_not_hide_the_gap(tell, another):
    """``check --every`` looks at each series. All others are as they were published."""
    made = another("interrupted")
    [attempt] = launches(made, "interrupted")
    lost = made.candidate("collect", "--series", "interrupted", "--lost", attempt)
    alone, every = made.candidate("check", "--series", "control"), made.candidate("check", "--every", "--no-fetch")
    tell(row="C1", changed="the same, next to a complete series", fixed=FIXED, control="the check of the other series alone")
    asked(tell, [attempt], [DIFFERENCE], {"the loss": lost, "the complete series": alone, "every series": every}, {DIFFERENCE: [attempt]})
    tell(expected="exit status 0 for the complete series, and 1 for all of them, with the name of the other one")
    assert lost.status == alone.status == 0, alone.said
    last = every.lines[-1]
    assert every.status == 1 and "but not interrupted" in last and "control" not in last, last
    assert "lost" in gap(every, "interrupted", DIFFERENCE, attempt), every.said


# -------------------------------------------------------------------------- C2


@pytest.mark.parametrize("proofs", ["once", "twice"])
def test_c2_a_proof_of_one_comparison_says_nothing_about_another(tell, another, proofs):
    """With two proofs for the one there are as many judged runs as comparisons, and still nobody has looked at the other one."""
    made = another("partly", commit=proofs)
    rows = made.rows("partly")
    good = sorted(one for one, row in rows.items() if row["comparison"] == PROOF)
    [lost], known = [one for one, row in rows.items() if row["comparison"] == DIFFERENCE], launches(made, "partly")
    done = {"both": made.candidate("check", "--series", "partly"), "the one with a proof": made.candidate("check", PROOF, "--series", "partly")}
    counted, runs, wrote = report(made)
    started, plan = starts(made, DIFFERENCE, "--series", "partly")
    tell(row="C2", changed=f"{PROOF} has {len(good)} good runs, and the only run of {DIFFERENCE} is lost", fixed=FIXED)
    asked(tell, known, [PROOF, DIFFERENCE], done | {"the report": wrote, "the next run": plan}, {DIFFERENCE: [lost]})
    tell(expected=f"exit status 1 that names {DIFFERENCE}, and 0 for {PROOF} alone", selected=sorted(counted), launched=started)
    tell(control=f"the check of {PROOF} alone")
    judged = looked_at(done["both"])[0]
    assert len(good) == {"once": 1, "twice": 2}[proofs] and all(judged[one] == "finished, EQUIVALENT" for one in good), judged
    assert done["both"].status == 1 and "lost" in gap(done["both"], "partly", DIFFERENCE, lost), done["both"].said
    assert not any(f"no outcome of {PROOF} " in line for line in done["both"].lines)
    assert done["the one with a proof"].status == 0 and lost not in done["the one with a proof"].said, done["the one with a proof"].said
    assert counted == {PROOF} and started and "lost" in runs[lost]["why not"]


# -------------------------------------------------------------------------- C3


def test_c3_a_good_run_after_a_lost_one_is_enough(tell, another):
    made = another("retried")
    rows = made.rows("retried")
    [lost], [good] = ([one for one, row in rows.items() if (row["state"] == "lost") == gone] for gone in (True, False))
    checked = made.candidate("check", "--series", "retried")
    counted, runs, wrote = report(made)
    started, plan = starts(made, DIFFERENCE, "--series", "retried")
    tell(row="C3", changed=f"{lost} is lost, and {good} came after it", fixed=FIXED, control="itself")
    asked(tell, launches(made, "retried"), [DIFFERENCE], {"the check": checked, "the report": wrote, "the next run": plan}, {})
    tell(expected="exit status 0. Both runs are named, only the second one counts, and nothing runs again", selected=sorted(counted), launched=started)
    assert launches(made, "retried") == [lost, good] and checked.status == 0, checked.said
    assert lost in checked.said and looked_at(checked)[0][good] == "finished, DIFFERENT", checked.said
    assert (runs[lost]["counts"], runs[good]["counts"]) == (False, True) and counted == {DIFFERENCE} and not started


# -------------------------------------------------------------------------- C4


def test_c4_a_run_that_was_out_of_time_is_an_outcome(tell, another):
    """The record of the run is complete, and shows how it ended. That is something to check, and no proof."""
    made = another("unanswered")
    [one], known = made.rows("unanswered"), launches(made, "unanswered")
    checked = made.candidate("check", "--series", "unanswered")
    counted, runs, wrote = report(made)
    started, plan = starts(made, PROOF, "--series", "unanswered")
    tell(row="C4", changed=f"nothing. {one} is a genuine run that was stopped after its second", fixed=FIXED, control="itself")
    asked(tell, known, [PROOF], {"the check": checked, "the report": wrote, "the next run": plan}, {})
    tell(expected="exit status 0 and zero proofs, no credit, and the next run starts", selected=sorted(counted), launched=started)
    assert checked.status == 0 and "0 proofs" in checked.said and looked_at(checked)[0][one].startswith("timed_out"), checked.said
    assert counted == set() and runs[one]["state"] == "timed_out" and started


# -------------------------------------------------------------------------- C5


def absent(path):
    path.unlink()


def corrupt(path):
    data = bytearray(path.read_bytes())
    data[len(data) // 2] ^= 1
    path.write_bytes(data)


@pytest.mark.parametrize("which", ["the failed run", "the proof"])
@pytest.mark.parametrize("damage", [absent, corrupt], ids=["absent", "corrupt"])
def test_c5_a_published_file_cannot_be_given_up(tell, another, damage, which):
    """The other run of the same comparison is in order, so there is an outcome. The missing evidence stays missing.

    The clone is a shallow one, and getting a file from elsewhere is switched off. So its history does not have the file either.
    """
    source = another("control")
    pair = answers(source, "control", PROOF)
    one, other = pair if which == "the failed run" else reversed(pair)
    pack = LEDGERS / f"{one}.tar.xz"
    genuine = (source.root / pack).read_bytes()
    damage(source.root / pack)
    source.commit(f"The packed file of {one} is {damage.__name__}")
    made = another("control", "--depth", "1", of=source.root.as_uri())
    ledger = made.ledger("control")
    before = ledger.read_bytes()
    words = ["--series", "control", "--no-fetch"]
    done = {"the check": made.candidate("check", *words), "giving it up": made.candidate("collect", "--series", "control", "--lost", one)}
    kept = ledger.read_bytes() == before
    # Somebody writes the loss into the ledger by hand.
    data = json.loads(before)
    [row] = [row for row in data["attempts"] if row["attempt"] == one]
    was = dict(row)
    row.clear()
    row.update({key: was[key] for key in ("attempt", "comparison", "budget")} | {"state": "lost", "reason": "somebody said that nothing is left of it"})
    ledger.write_text(json.dumps(data, indent=1) + "\n")
    made.commit("Written by hand")
    done["the check after that"] = made.candidate("check", *words)
    ledger.write_bytes(before)
    (made.root / pack).write_bytes(genuine)
    made.commit("Both files as they were")
    done["restored"] = made.candidate("check", *words)
    tell(
        row="C5",
        changed=f"the packed file of {one}, {which}, is {damage.__name__}. {other} is in order",
        fixed=FIXED,
        control="the check of the restored clone",
    )
    asked(tell, launches(made, "control"), [PROOF, DIFFERENCE], done, {})
    tell(expected=f"exit status 1 that names {one}, a refusal of --lost that leaves the ledger alone, 1 again, and 0 with the file back")
    for name in ("the check", "the check after that"):
        assert done[name].status == 1 and any(one in line for line in looked_at(done[name])[1]), done[name].said
        assert other in looked_at(done[name])[0], done[name].said
    assert done["giving it up"].status not in (0, 1) and one in done["giving it up"].said and kept, done["giving it up"].said
    assert done["restored"].status == 0, done["restored"].said


# -------------------------------------------------------------------------- C6


def test_c6_a_complete_series_passes(tell, another):
    made = another("control")
    checked = made.candidate("check", "--series", "control")
    judged, _ = looked_at(checked)
    tell(row="C6", changed="nothing", fixed=FIXED, control="itself", expected="exit status 0, with all four runs judged")
    asked(tell, launches(made, "control"), [PROOF, DIFFERENCE], {"the check": checked}, {})
    assert checked.status == 0 and judged.keys() == made.rows("control").keys(), checked.said
    assert sorted(judged[one] for one in judged if judged[one].startswith("finished")) == ["finished, DIFFERENT", "finished, EQUIVALENT"]


def test_c6_a_series_that_asks_for_nothing_is_not_complete(tell, another):
    """Its run is on record and in order, so nothing else can be wrong with it."""
    made = another("nothing")
    [one] = made.rows("nothing")
    checked = made.candidate("check", "--series", "nothing")
    alone = made.candidate("check", *named(DIFFERENCE), "--series", "nothing")
    tell(row="C6", changed="the frozen series asks for no comparison", fixed=FIXED, control=f"the check that asks for {DIFFERENCE}")
    asked(tell, launches(made, "nothing"), [], {"the check": checked, f"asked for {DIFFERENCE}": alone}, {})
    tell(expected=f"exit status 1, because nobody asked for anything, and 0 for {DIFFERENCE}")
    problems = [line for line in looked_at(checked)[1] if "nobody asked for any comparison of the series nothing" in line]
    assert checked.status == 1 and len(problems) == 1 and ", and there are 1 problems" in checked.said, checked.said
    assert alone.status == 0 and looked_at(alone)[0][one] == "finished, DIFFERENT", alone.said


def test_c6_a_larger_request_names_what_is_missing(tell, another):
    """Three more comparisons are asked for, and the series has no run of them. What it has is judged all the same."""
    made = another("control")
    missing = ["sum1d-gcc", "sum1d-llvm", "vdotr-gcc"]
    checked = made.candidate("check", PROOF, *missing, "--series", "control")
    judged, lines = looked_at(checked)
    tell(row="C6", changed=f"the check is asked for {', '.join(missing)} as well", fixed=FIXED, control="test_c6_a_complete_series_passes")
    asked(tell, launches(made, "control"), [PROOF, *missing], {"the check": checked}, {one: [] for one in missing})
    tell(expected="exit status 1 with exactly these names, and both runs of the other comparison are judged")
    assert checked.status == 1 and [line.split()[0] for line in lines if "has no attempt in the series control" in line] == missing, checked.said
    assert sorted(judged) == sorted(answers(made, "control", PROOF)) and "finished, EQUIVALENT" in judged.values(), checked.said
