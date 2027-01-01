"""One instruction in two encodings. VEX reads some moves between two registers in another way if they look like a store.

Every function here also runs on this processor.
"""

import re

import building
import pytest
from building import BUILD, X86

from invexalign.execution import image, native
from invexalign.execution.confirm import AGREES, SIDES
from invexalign.execution.engines import replay_on
from invexalign.proof.outcome import DIFFERENT, EQUIVALENT

NAMES = ["merge_like_a_load", "merge_like_a_store"]


@pytest.fixture(autouse=True)
def processor():
    try:
        if native.runner(X86):
            pytest.skip("this needs an x86-64 processor")
    except native.Unavailable as problem:
        pytest.skip(str(problem))


def outcome(left, right):
    case = building.case(*((X86, "encodings.so", f) for f in (left, right)), {"X": 32, "Y": 32}, [], returns=32)
    return case, building.run(case, building.find_bitwuzla(), jobs=2, engines=("lifted", "unicorn", "native"))


def test_the_two_encodings_are_really_two():
    file = image.load((BUILD / X86 / "encodings.so").read_bytes())
    codes = [file.code(file.symbol(name)) for name in NAMES]
    assert [next(op for op in (b"\xf3\x0f\x10\xc8", b"\xf3\x0f\x11\xc1") if op in code)[2] for code in codes] == [0x10, 0x11]
    # Both of them say: take the lowest number of register 0 into register 1.
    listing = (BUILD / X86 / "encodings.dis").read_text()
    for name in NAMES:
        code = listing.partition(f"<{name}>:")[2].partition("\n\n")[0]
        assert re.findall(r"movss\s+(%xmm\d), (%xmm\d)", code) == [("%xmm0", "%xmm1")]


@pytest.mark.parametrize("name", NAMES)
def test_movss_between_registers_keeps_the_upper_lanes(name):
    """VEX took them from register 0 in the encoding of a store. That register has X in every lane, and the result is Y."""
    assert outcome(name, "second")[1].verdict == EQUIVALENT


@pytest.mark.parametrize("name", NAMES)
def test_the_answer_of_the_wrong_reading_is_a_difference(name):
    case, found = outcome(name, "first")
    assert found.verdict == DIFFERENT, found.reason
    replays = replay_on(("unicorn", "native"), (case.left.binary, case.right.binary))(found.problem, found.counterexample.pair.sample)
    assert sorted((r.engine, r.side, r.result) for r in replays) == [(engine, side, AGREES) for engine in ("native", "unicorn") for side in SIDES]
