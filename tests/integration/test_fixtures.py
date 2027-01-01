"""T02: the built fixtures, run as machine code, against the specification."""

import random

import oracle
import pytest

SEED = 20190622
LENGTHS = [0, 1, 2, 3, 4, 5, 8, 9]
LARGER_LENGTHS = [254, 255, 1000, 1001, 4096, 4097]


def patterns(length: int):
    draw = random.Random(f"{SEED}/{length}")
    yield "zeros", [0] * length
    yield "ones", [0xFFFFFFFF] * length
    yield "alternating", [0xAAAAAAAA if i % 2 else 0x55555555 for i in range(length)]
    yield "random", [draw.getrandbits(32) for _ in range(length)]


@pytest.fixture(params=oracle.ISAS)
def isa(request):
    if oracle.runner(request.param) is None:
        pytest.skip(f"no emulator for {request.param}")
    return request.param


@pytest.mark.parametrize("residue", [0, 4])
@pytest.mark.parametrize("name", oracle.BUFFER_FUNCTIONS)
def test_buffer_functions(isa, name, residue):
    lengths = LENGTHS + (LARGER_LENGTHS if name in ("flip_words", "flip_pairs") else [])
    guards = None
    for length in lengths:
        for label, words in patterns(length):
            result, before, after = oracle.run_buffer(isa, name, words, residue)
            assert result == oracle.expected_buffer(name, words), (length, label)
            guards = guards or (before, after)
            assert (before, after) == guards, "guard bytes changed"
    beyond = bytes(0x5A ^ i for i in range(16))
    if name == "flip_pairs_past_end":  # the one mutant that writes there
        beyond = bytes(4) + beyond[4:]
    assert guards == (bytes(0xA5 ^ i for i in range(16 + residue)), beyond)


@pytest.mark.parametrize("residue", [0, 4])
def test_mutants_differ_from_the_specification_only_where_intended(isa, residue):
    assert oracle.run_buffer(isa, "flip_pairs_low_half", [0, 0], residue)[0] == [0xFFFFFFFF, 0]
    assert oracle.run_buffer(isa, "flip_pairs_skip_odd", [0], residue)[0] == [0]
    magic = [oracle.MAGIC, oracle.MAGIC]
    assert oracle.run_buffer(isa, "flip_pairs_magic", magic, residue)[0] == magic


@pytest.mark.parametrize("name", oracle.VALUE_FUNCTIONS)
def test_value_functions(isa, name):
    draw = random.Random(f"{SEED}/{name}")
    corners = [0, 1, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, oracle.MAGIC]
    pairs = [(a, b) for a in corners for b in corners]
    pairs += [(draw.getrandbits(32), draw.getrandbits(32)) for _ in range(20)]
    for a, b in pairs:
        assert oracle.run_value(isa, name, a, b) == oracle.expected_value(name, a, b), (hex(a), hex(b))
