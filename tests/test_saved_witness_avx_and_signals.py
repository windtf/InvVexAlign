"""A of the third review, for what only later versions of the tool can compare: code with AVX, and functions that a signal stops.

Unicorn does not know AVX. So for such code the processor is the only witness, and a check without it has nobody to hold the row
against. When a signal stops a function, there is no result either. The row has the signal and the instruction instead, and the
engine says both once more in its own words. These have to fit, too.

The tests are made like those of ``test_saved_witness.py``: a genuine witness, one change in the file, and a manifest that fits.
"""

import functools
import json
import shutil
import signal

import evidence
import oracle
import pytest
from disposable import unpacked
from records import ROOT, digest, ran
from test_saved_witness import CASE, INDEPENDENT, SIDE, doubled, read, row_of, told
from test_saved_witness import commands as five

from invexalign import native
from invexalign.bundle import damaged
from invexalign.confirm import AGREES, SIDES, SKIPPED
from invexalign.verify import DIFFERENT, UNDECIDED

pytest_plugins = ["telling"]
pytestmark = pytest.mark.skipif(oracle.runner("x86_64") != [] or "avx2" not in native.features(), reason="this needs an x86-64 processor with AVX2")
AVX, DIVIDES = ROOT / "tests" / "unaligned" / "cases" / "avx.toml", ROOT / "tests" / "contradiction" / "one-divides.toml"
WITNESS, FAULT = "counterexample.json", "fault.json"
#: How the five commands of the review end for each intact witness. Without the processor, nobody can confirm a difference with AVX.
#: The finding about a signal is no verdict. The answer is UNKNOWN, and that needs no witness.
INTACT = {AVX: [2, 0, 2, 0, 2], DIVIDES: [0, 0, 0, 0, 0]}
REFUSED = [1] * 5
FIXED = "both programs, the case file, the input, the outputs of both sides, every other row, every label, and the manifest fits"


def commands(folder, case):
    return five(folder, case, {AVX: WITNESS, DIVIDES: FAULT}[case])


@pytest.fixture(scope="module")
def genuine(tmp_path_factory):
    """A real difference with AVX and a real finding about a signal, both from the command itself."""

    @functools.cache
    def give(case):
        folder = tmp_path_factory.mktemp("genuine") / "bundle"
        made = ran("verify", case, "--out", folder, "--native", "--quiet")
        assert made.first.startswith({AVX: DIFFERENT, DIVIDES: UNDECIDED}[case]), made.said
        return folder

    return give


@pytest.fixture
def turned_down(tell, genuine, tmp_path):
    """Change one row of a witness, and see that all five commands refuse it and name the place. With the original back, they do what they did.

    ``before`` is the reason that a version before the repair gave, if it refused the change already.
    """

    def see(case, engine, side, change, words, before=None, **facts):
        folder, file = tmp_path / "bundle", {AVX: WITNESS, DIVIDES: FAULT}[case]
        shutil.copytree(genuine(case), folder)
        evidence.edit(file, lambda saved: change(row_of(saved, engine, side)))(folder)
        evidence.reseal(folder)
        assert damaged(folder) == [] and digest(folder / file) != digest(genuine(case) / file)
        done, saved = commands(folder, case), read(folder, file)
        row = {name: value for name, value in row_of(saved, engine, side).items() if name in ("engine", "side", "result", "detail", "output")}
        tell(
            fixed=FIXED,
            reached={"this row": row, "the output of its side": saved[side]["output"]},
            commands=told(done),
            expected="exit status 1 five times",
            **facts,
        )
        for name in (file, "manifest.json"):
            shutil.copyfile(genuine(case) / name, folder / name)
        restored = [one.status for one in commands(folder, case).values()]
        tell(restored={"exit statuses": restored}, exit_status=[one.status for one in done.values()])
        assert [one.status for one in done.values()] == REFUSED, "\n".join(one.said for one in done.values())
        reason = (f"the record of {engine} about the {side} function says that it agrees", *words)
        for one in done.values():
            assert all(word in one.said for word in reason) or (before and before in one.said), one.said
        assert restored == INTACT[case]

    return see


@pytest.mark.parametrize("case", INTACT, ids=["with AVX", "with a signal"])
def test_a1_the_intact_witness_holds(tell, genuine, case):
    folder = genuine(case)
    saved, done = read(folder, {AVX: WITNESS, DIVIDES: FAULT}[case]), commands(folder, case)
    rows = {(r["engine"], r["side"]): [r["result"], r["detail"], r.get("output")] for r in saved["replayed on"]}
    tell(
        row="A1",
        changed="nothing",
        fixed="everything",
        control="this test",
        expected=f"exit status {INTACT[case]}",
        exit_status=[one.status for one in done.values()],
    )
    tell(reached={" ".join(where): row for where, row in rows.items()}, commands=told(done))
    assert [one.status for one in done.values()] == INTACT[case], "\n".join(one.said for one in done.values())
    by_itself = {where: row for where, row in rows.items() if where[0] in INDEPENDENT}
    if case == AVX:
        assert {where[0]: row[0] for where, row in by_itself.items()} == {"unicorn": SKIPPED, "native": AGREES}
    else:
        assert all(row[0] == AGREES for row in by_itself.values()) and len(by_itself) == 4
        assert {rows["native", side][2].get("stopped by") for side in SIDES} == {"SIGFPE", None}


@SIDE
def test_a2_with_avx_one_bit_of_the_only_witness(turned_down, genuine, side):
    """The file has no other row that could confirm this side. So the version before the repair missed one, and refused it as well."""
    then = row_of(read(genuine(AVX)), "native", side)["output"]["return value"]
    now = hex(int(then, 16) ^ 1)
    changed = f"one bit of what the processor returned for the {side} function, and no other engine can run it"
    turned_down(
        AVX,
        "native",
        side,
        lambda row: row["output"].update({"return value": now}),
        [now, then],
        before=f"on its own record no independent engine has left the {side} function's output on record",
        row="A2",
        changed=changed,
        control="test_a1_the_intact_witness_holds",
    )


def another_signal(row):
    row["output"]["stopped by"] = "SIGSEGV"


def another_place(row):
    row["output"]["at"] = "+0x6"


def in_other_words(row):
    """The output stays. Only what the engine says itself is about another signal."""
    row["detail"] = {"unicorn": "it was stopped by SIGSEGV at +0x4", "native": row["detail"].replace("signal 8", f"signal {signal.SIGSEGV.value}")}[
        row["engine"]
    ]


def in_words_about_another_place(row):
    row["detail"] = (
        row["detail"][: row["detail"].index(" at ")]
        + {"unicorn": " at +0x6", "native": f" at {int(row['entry point'], 16) + 6:#x}, exception 0"}[row["engine"]]
    )


def in_no_words(row):
    row["detail"] = ""


def it_came_back(row):
    row.update(output={"return value": "0x0"}, detail="")


#: What the row of an engine says about the function that divides by zero, and what the reason has to name.
SIGNALS = {
    "another signal": (another_signal, ["SIGSEGV", "SIGFPE"]),
    "another place": (another_place, ["+0x6", "+0x4"]),
    "another signal in its own words": (in_other_words, ["SIGFPE at +0x4"]),
    "another place in its own words": (in_words_about_another_place, ["SIGFPE at +0x4"]),
    "no word about the signal": (in_no_words, ["''", "SIGFPE at +0x4"]),
    "it came back": (it_came_back, ["'stopped by'"]),
}


@pytest.mark.parametrize(("change", "words"), SIGNALS.values(), ids=SIGNALS)
@pytest.mark.parametrize("engine", INDEPENDENT)
def test_a3_a_signal_is_a_result_like_any_other(turned_down, genuine, engine, change, words):
    changed = f"what {engine} says about the function that a signal stops: {change.__name__.replace('_', ' ')}"
    turned_down(DIVIDES, engine, "left", change, words, row="A3", changed=changed, control="test_a1_the_intact_witness_holds")


@pytest.mark.parametrize("engine", INDEPENDENT)
def test_a3_the_function_that_came_back(turned_down, engine):
    """The other side returned. A row that lets a signal stop it, too, agrees with the first function and not with this one."""

    def stopped(row):
        place = {"unicorn": "+0x4", "native": f"{int(row['entry point'], 16) + 4:#x}, exception 0"}[engine]
        row.update(
            output={"stopped by": "SIGFPE", "at": "+0x4"}, detail=f"it was {'stopped by SIGFPE' if engine == 'unicorn' else 'ended by signal 8'} at {place}"
        )

    changed = f"{engine} says that the function that came back was stopped by the signal, too"
    turned_down(DIVIDES, engine, "right", stopped, ["'return value'"], row="A3", changed=changed, control="test_a1_the_intact_witness_holds")


# ------------------------------------------------- registers that older files do not know


def without_segments(saved):
    for side in SIDES:
        for name in ("fs", "gs"):
            del saved[side]["registers at entry"][name]


def test_a5_a_new_file_has_every_register(tell, tmp_path):
    """The first files of version 2 knew nothing of the segments. This one is newer, and it says too little without them."""
    folder = tmp_path / "bundle"
    made = ran("verify", CASE, "--out", folder, "--native", "--quiet")
    evidence.edit(WITNESS, without_segments)(folder)
    evidence.reseal(folder)
    done = five(folder)
    tell(row="A5", changed="the witness has no value for fs and gs", fixed=FIXED, control="test_a1_the_intact_witness_holds", commands=told(done))
    tell(expected="exit status 1 or 3, and the reason names both registers", exit_status=[one.status for one in done.values()])
    assert made.status == 1 and [one.status for one in done.values()] == [1, 1, 3, 3, 1]
    assert all("it has no value for fs, gs of the left function" in one.said for one in done.values()), done


OLD = "20261229T211723Z-s000-gcc-wrong-lane-m3c"


def test_a5_an_old_file_and_one_more_register(tell, tmp_path):
    """A published witness of an earlier version. The same input stands beside it with a conflict, and with a value for a register that
    the witness does not know. That does not make it another input.
    """
    case = ROOT / "parity" / "cases" / "s000-gcc-wrong-lane.toml"
    unpacked(ROOT / "parity" / "attempts" / "candidate" / f"{OLD}.tar.xz", tmp_path, OLD)
    folder = tmp_path / "attempts" / OLD / "bundle"
    saved, before = read(folder), five(folder, case)

    def with_segments(copy):
        for side in SIDES:
            copy[side]["registers at entry"] |= {"fs": "0x1000", "gs": "0x2000"}

    row = row_of(saved, "unicorn", "right")
    # That run had no processor among its engines. So the conflict is one of Unicorn, about the same input.
    doubled(folder, "right", with_segments, engine=row["engine"])
    done = five(folder, case)
    tell(row="A5", changed="the same input is there once more, with a conflict and with values for fs and gs", fixed=f"the witness itself, {FIXED}")
    tell(reached={"registers that the witness lacks": sorted({"fs", "gs"} - saved["left"]["registers at entry"].keys())}, control="the witness alone")
    tell(expected="exit status 1 five times, and the other file is named", commands=told(done), exit_status=[one.status for one in done.values()])
    assert json.loads((folder / "result.json").read_text())["schema"] == 2 and "fs" not in saved["left"]["registers at entry"]
    assert [one.status for one in before.values()] == [0, 0, 0, 0, 2], "\n".join(one.said for one in before.values())
    assert [one.status for one in done.values()] == REFUSED, "\n".join(one.said for one in done.values())
    assert all("unconfirmed-1.json is about the same input" in one.said for one in done.values())
