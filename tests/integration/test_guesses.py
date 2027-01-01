"""Values that the manual of x86-64 leaves to the processor. The programs are in fixtures/src/guesses.c.

The manual says how far an estimate of 1/x may be off, but not what it is. And if ``bsfl`` finds no bit, some older
processors clear the upper half of the register, and all others leave it alone. When the lifted code runs, it has to put
some value there, and so has an emulator. Unicorn happens to take the same one. So the two agreed about runs that no
processor of today makes, and the tool called functions different that give the same on all of these.

Now a run keeps track of what comes of such a value: registers, bytes in memory, and the way through the function. No
engine has a say about a run whose result comes of one. If the value gets lost on the way, everything counts as before.
"""

import json
import struct

import oracle
import pytest
from building import BUILD, ROOT, X86, described
from toy import A, N, branch, function, go

from invexalign.cli import main
from invexalign.execution import confirm, engines
from invexalign.execution.confirm import AGREES, SIDES, SKIPPED, conflict
from invexalign.execution.engines import Job, replay_on
from invexalign.lifting.lift import IMAGE_BASES, lift
from invexalign.model.case import from_mapping
from invexalign.model.machine import EXIT, PUBLIC, Block, Check, Load, Open, Store
from invexalign.model.machine import run as go_through
from invexalign.model.traces import FOUND, Sample, prepare, start
from invexalign.proof import bundle
from invexalign.proof.outcome import DIFFERENT, EQUIVALENT, UNDECIDED
from invexalign.run import run
from invexalign.smt import floats
from invexalign.smt.floats import F32
from invexalign.smt.terms import HeapValue, add, bv, eq, evaluate, ite, low, not_, var, zext

FILE = BUILD / X86 / "guesses.so"
BOTH = pytest.mark.parametrize("kind", ["inverse", "root"])
ASKED = {"the emulator": ("lifted", "unicorn"), "the processor, too": ("lifted", "unicorn", "native")}
#: Some tests ask this processor.
HERE = pytest.mark.skipif(oracle.runner(X86) != [], reason="this needs an x86-64 processor")
EVERYBODY = pytest.mark.parametrize("asked", [pytest.param(asked, id=name, marks=[HERE] if "native" in asked else []) for name, asked in ASKED.items()])
WHY, WAY = "the manual leaves a value to the processor, the lifted code has made one up, and {} depends on it", "the way through the function"
THREE = 0x40400000
#: For zeros, infinities and NaNs the manual says what comes out. It leaves open what does for 3, for the smallest number, and for a very large one.
SETTLED, OPEN = (0, F32.infinity, F32.infinity | F32.quiet, F32.infinity | 1), (THREE, 1, 0x7F000000)
NUMBERS = [value | sign for value in (*SETTLED, *OPEN) for sign in (0, F32.sign)]
#: Pairs of functions that give the same on the usual processors, with the input for which the lifted code makes up another value, and what comes of it.
EQUAL = {
    ("inverse_has_every_bit", "no"): (THREE, "rax"),
    ("root_has_every_bit", "no"): (THREE, "rax"),
    ("first_bit", "first_bit_if_any"): (0, "rax"),
    ("last_bit", "last_bit_if_any"): (0, "rax"),
    ("no_by_the_stack", "no"): (0, "rax"),
    ("no_by_a_jump", "no"): (0, WAY),
    ("word_by_the_bit", "word_by_a_test"): (0, WAY),
}
PAIRS = pytest.mark.parametrize("pair", EQUAL, ids=[left for left, _ in EQUAL])


def compared(left, right, **contract):
    """Functions of four numbers at X, which leave four numbers at Y. Or else functions of one number, with two words at Y."""
    pair = ((X86, FILE.name, left), (X86, FILE.name, right))
    if left.startswith(("inverses", "roots")):
        arrays = [{"name": name, "base": name.upper(), "count": 4, "stride": 4, "align": 4} for name in ("x", "y")]
        return from_mapping(described(*pair, {"X": 64, "Y": 64}, arrays, separate=True, **contract), ROOT)
    words = [{"name": "y", "base": "Y", "count": 2, "stride": 4, "align": 4}]
    return from_mapping(described(*pair, {"X": 32, "Y": 64}, words, returns=64, **contract), ROOT)


def functions(case):
    sides = zip((case.left, case.right), IMAGE_BASES, strict=True)
    return case.problem(*(lift(side.binary, side.symbol, side.abi, base, case.contract) for side, base in sides))


def checked(outcome, case, folder, asked):
    """The full check of the evidence: how it ends, and its report."""
    bundle.write(outcome, case, folder / "bundle")
    more = ["--native"] if "native" in asked else []
    status = main(["recheck", str(folder / "bundle"), "--regenerate", *more, "--jobs", "1", "--report", str(folder / "report.json")])
    return status, json.loads((folder / "report.json").read_text())


# ------------------------------------------------------- what comes of a value

GUESS, LOADED, HALF = var("open0", 64), var("load0", 64), var("load0", 32)
ZERO, ONE = eq(N, bv(0, 64)), eq(N, bv(1, 64))
#: What a block does after it has made up a value, and what holds something that comes of it: registers, how many bytes, and the way.
BLOCKS = {
    "a register": ((), {"i": add(GUESS, A)}, ({"i"}, 0, False)),
    "the one of two that was chosen": ((), {"i": ite(ONE, GUESS, A)}, ({"i"}, 0, False)),
    "the one of two that was not chosen": ((), {"i": ite(ONE, A, GUESS)}, (set(), 0, False)),
    "a choice": ((), {"i": ite(eq(GUESS, bv(0, 64)), N, A)}, ({"i"}, 0, False)),
    "memory": ((Store("+1", A, GUESS),), {}, (set(), 8, False)),
    "memory, half of which is written again": ((Store("+1", A, GUESS), Store("+2", A, low(N, 32))), {}, (set(), 4, False)),
    "a load of one byte of it": ((Store("+1", A, GUESS), Load("+2", add(A, bv(7, 64)), 4, HALF)), {"i": zext(HALF, 64)}, ({"i"}, 8, False)),
    "a load from next to it": ((Store("+1", A, GUESS), Load("+2", add(A, bv(8, 64)), 4, HALF)), {"i": zext(HALF, 64)}, (set(), 8, False)),
    "a store that does not happen": ((Store("+1", A, GUESS, guard=ZERO),), {}, (set(), 0, False)),
    "a load that does not happen": ((Load("+1", A, 8, LOADED, guard=ZERO, otherwise=GUESS),), {"i": LOADED}, ({"i"}, 0, False)),
    "a load that does happen": ((Load("+1", A, 8, LOADED, guard=ONE, otherwise=GUESS),), {"i": LOADED}, (set(), 0, False)),
    "where a load goes": ((Load("+1", add(A, GUESS), 8, LOADED),), {}, (set(), 0, True)),
    "whether a store happens": ((Store("+1", A, N, guard=eq(GUESS, bv(0, 64))),), {}, (set(), 0, True)),
    "whether it faults": ((Check("+1", eq(GUESS, bv(0, 64)), "a division by zero"),), {}, (set(), 0, True)),
    "whether it faults, and it does": ((Check("+1", not_(eq(GUESS, bv(0, 64))), "a division by zero"),), {}, (set(), 0, True)),
}


def followed(*blocks):
    """What comes of the made-up values in a run. The register ``n`` is one, and ``a`` leads to memory."""
    place = 0x1000
    memory, layout = {PUBLIC: HeapValue({}, 0)}, {PUBLIC: ((place, place + 64, True),)}
    found = go_through(function("some", *blocks), {"a": place, "n": 1, "i": 0, "p": 0, "r": 0, "ra": 0, "pc": 0}, memory, layout, 10).guesses
    return found.registers, len(found.memory[PUBLIC]), found.way


@pytest.mark.parametrize("name", BLOCKS)
def test_what_comes_of_a_made_up_value(name):
    events, registers, wanted = BLOCKS[name]
    assert followed(Block("+0", events=(Open("+0", GUESS, bv(0, 64)), *events), exits=go(EXIT, after=1 + len(events), **registers))) == wanted


def test_it_is_followed_from_block_to_block():
    first = Block("+0", events=(Open("+0", GUESS, bv(0, 64)),), exits=go("+1", after=1, i=GUESS, p=GUESS, r=GUESS))
    i, p = var("i", 64), var("p", 64)
    assert followed(first, Block("+1", exits=go(EXIT, i=N, n=p))) == ({"p", "r", "n"}, 0, False)
    turn = Block("+1", exits=branch(eq(i, bv(0, 64)), "+2", "+3", i=N, p=N, r=N))
    assert followed(first, turn, Block("+2", exits=go(EXIT)), Block("+3", exits=go(EXIT))) == (set(), 0, True)


@pytest.mark.parametrize("name", ["recip", "rsqrt"])
def test_which_estimates_the_manual_leaves_open(name):
    mode, x = var("mode", 2), var("x", 32)
    estimate, root = (floats.arithmetic("x86_64", operation, mode, x) for operation in (name, "sqrt"))
    for value in NUMBERS:
        known = {}
        for term in (estimate, root):
            evaluate(term, {"mode": 0, "x": value}, known)
        assert floats.makes_an_estimate(estimate, known) == (value & ~F32.sign in OPEN), hex(value)
        assert not floats.makes_an_estimate(root, known)
    assert not floats.makes_an_estimate(estimate, {})  # the run went another way


# -------------------------------------------------------------- what counts


@HERE
@BOTH
@pytest.mark.parametrize("value", NUMBERS, ids=hex)
def test_nobody_has_a_say_about_an_estimate(kind, value):
    """One of the four numbers is enough. About zeros, infinities and NaNs, the emulator and the processor agree with the lifted code."""
    problem = functions(compared(f"{kind}s", f"{kind}s_one_by_one"))
    sample = Sample("one", FOUND, {"X": 0x10000, "Y": 0x20000}, {"x": struct.pack("<4I", 0, 0, value, 0), "y": bytes(16)}, seed="guesses")
    found = replay_on(ASKED["the processor, too"], [FILE, FILE])(problem, sample)
    others = [(replay.engine, replay.side, replay.result, replay.detail) for replay in found if replay.independent]
    result = (SKIPPED, WHY.format("memory")) if value & ~F32.sign in OPEN else (AGREES, "")
    assert others == [(engine, side, *result) for side in SIDES for engine in ("unicorn", "native")]
    assert not conflict(found) and confirm.unseen(found) == (result[0] == SKIPPED)


@HERE
@PAIRS
def test_the_emulator_makes_up_the_same_value(pair):
    """So its agreement says nothing. The processor gives what the other function gives."""
    problem, (value, _) = functions(compared(*pair)), EQUAL[pair]
    nearest = {"L.sseround": 0}  # the exact number depends on the way to round, and an estimate does not
    words = {"y": struct.pack("<2I", 7, 8)}
    sample = Sample("one", FOUND, {"X": value, "Y": 0x20000}, words, seed="guesses", registers=nearest)

    def said(engine, party):
        setup = prepare(problem, party, sample)
        job = Job(problem, party, sample, setup, FILE, start(problem, party, setup, 100))
        return getattr(engines, engine)(job).output.values["return value"]

    left, right = problem.parties
    assert said("lifted", left) == said("unicorn", left) != said("native", left) == said("native", right) == said("lifted", right)


@PAIRS
@EVERYBODY
def test_functions_that_are_equal_there_are_not_called_different(pair, asked, bitwuzla, tmp_path):
    case, (_, what) = compared(*pair), EQUAL[pair]
    outcome = run(case, bitwuzla, jobs=1, engines=asked)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "unconfirmed") and WHY.format(what) in outcome.reason, outcome.reason
    assert all(confirm.unseen(example.replays) for example in (outcome.counterexample, *outcome.unconfirmed))
    status, report = checked(outcome, case, tmp_path, asked)
    assert status == 0 and report["verdict"] == "UNKNOWN" and not report["problems"]


@BOTH
@EVERYBODY
def test_a_zero_shows_that_two_functions_differ(kind, asked, bitwuzla, tmp_path):
    """A random number shows it as well, but nobody could confirm that. So no input is left in doubt."""
    case = compared(f"{kind}s", f"{kind}s_negated")
    outcome = run(case, bitwuzla, jobs=1, engines=asked)
    assert outcome.verdict == DIFFERENT and not outcome.unconfirmed, outcome.reason
    status, report = checked(outcome, case, tmp_path, asked)
    assert status == 0 and report["verdict"] == "DIFFERENT" and not report["doubt"]
    assert {replay["result"] for replay in report["replays"]} == {AGREES}


@BOTH
@EVERYBODY
def test_a_difference_that_only_other_numbers_show_stays_open(kind, asked, bitwuzla):
    outcome = run(compared(f"{kind}s", f"{kind}s_doubled"), bitwuzla, jobs=1, engines=asked)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "unconfirmed") and WHY.format("memory") in outcome.reason
    assert all(confirm.unseen(example.replays) for example in (outcome.counterexample, *outcome.unconfirmed))


@pytest.mark.parametrize("other", ["bit_or_33", "bit_or_33_by_a_jump", "bit_or_33_in_memory"])
@EVERYBODY
def test_a_value_that_gets_lost_does_no_harm(other, asked, bitwuzla, tmp_path):
    """These differ only for a number without any bit, where both have put another number in its place."""
    case = compared("bit_or_32", other)
    outcome = run(case, bitwuzla, jobs=1, engines=asked)
    assert outcome.verdict == DIFFERENT and outcome.counterexample.pair.sample.inputs["X"] == 0, outcome.reason
    assert checked(outcome, case, tmp_path, asked)[0] == 0


@pytest.mark.parametrize("pair", [("inverses", "inverses_one_by_one"), ("roots", "roots_one_by_one"), ("bit_or_33", "bit_or_33_by_a_jump")], ids="-".join)
def test_equal_functions_are_still_proved(pair, bitwuzla):
    """A proof takes an estimate for a number that depends only on what goes in, and an undefined result for anything at all."""
    outcome = run(compared(*pair), bitwuzla, jobs=1)
    assert outcome.verdict == EQUIVALENT, outcome.reason


@BOTH
@EVERYBODY
def test_a_fault_that_comes_of_an_estimate_is_not_confirmed(kind, asked, bitwuzla):
    """The function divides by what the estimate is off."""
    outcome = run(compared(f"{kind}_leaves_a_rest", "no", profile="historical"), bitwuzla, jobs=1, engines=asked)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "fault"), outcome.reason
    assert WHY.format(WAY) in outcome.contrast.doubt and confirm.unseen(outcome.contrast.replays)


@PAIRS
def test_older_evidence_of_such_a_difference_does_not_count(pair, bitwuzla, tmp_path, monkeypatch):
    case, asked = compared(*pair), ASKED["the emulator"]
    with monkeypatch.context() as before:
        before.setattr(Block, "guesses", False)
        outcome = run(case, bitwuzla, jobs=1, engines=asked)
        assert outcome.verdict == DIFFERENT, outcome.reason
        assert checked(outcome, case, tmp_path / "before", asked)[0] == 0
    status, report = checked(outcome, case, tmp_path / "now", asked)
    assert status and WHY.format(EQUAL[pair][1]) in report["doubt"]
