"""The relation finder: complete over the machine integers, not the rationals."""

import itertools
import random

import pytest

from invexalign.alignment.modular import relations


def holds(row, relation):
    return sum(c * x for c, x in zip(relation.coefficients, row, strict=True)) % 2**relation.bits == 0


def implied_by(found, count, width):
    """All coefficient vectors that follow from the relations, by brute force."""
    size = 2**width
    span = {(0,) * count}
    for relation in found:
        scale = 2 ** (width - relation.bits)
        step = tuple(c * scale % size for c in relation.coefficients)
        multiples = [tuple(k * c % size for c in step) for k in range(size)]
        span = {tuple((a + b) % size for a, b in zip(v, m, strict=True)) for v in span for m in multiples}
    return span


@pytest.mark.parametrize("seed", range(40))
def test_it_finds_every_relation_and_nothing_else(seed):
    draw = random.Random(seed)
    width, count = draw.choice([(2, 3), (3, 2), (3, 3), (2, 2)])
    rows = [[draw.randrange(2**width) for _ in range(count)] for _ in range(draw.randrange(1, 5))]
    found = relations(rows, count, width)
    assert all(holds(row, r) for row in rows for r in found)
    everything = {
        v for v in itertools.product(range(2**width), repeat=count) if all(sum(a * b for a, b in zip(v, row, strict=True)) % 2**width == 0 for row in rows)
    }
    assert implied_by(found, count, width) == everything


def test_the_paper_relation_and_the_parity_fact():
    """array' = array + 4*i and len' = len - i, with len' even."""
    draw = random.Random(1)
    rows = []
    for _ in range(12):
        base, i, rest = draw.getrandbits(62) * 4 % 2**64, draw.randrange(50), 2 * draw.randrange(50)
        rows.append([1, base, i, (base + 4 * i) % 2**64, i + rest, rest])
    found = relations(rows, 6, 64)
    space = [r for r in found if r.bits == 64]
    assert len(space) == 2
    assert all(holds([1, 8, 5, 28, 9, 4], r) for r in found)
    assert not all(holds([1, 8, 5, 28, 10, 5], r) for r in found)  # odd remainder
    assert not all(holds([1, 8, 5, 32, 9, 4], r) for r in found)  # wrong pointer
