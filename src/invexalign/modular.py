"""Linear relations between machine words, found from samples.

Machine arithmetic is arithmetic modulo 2**w, where not every number has an
inverse, so ordinary Gaussian elimination does not apply. This finds *all*
relations ``c1*x1 + c2*x2 + ... = 0 (mod 2**w)`` that hold on the samples. A
relation that only constrains the low bits, such as "x is even", appears as a
multiple of a power of two and is returned with its smaller modulus.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Relation:
    """``sum(coefficients[i] * x[i]) = 0`` modulo ``2**bits``."""

    coefficients: tuple[int, ...]
    bits: int


def valuation(value: int) -> int:
    """How many times two divides a nonzero number."""
    return (value & -value).bit_length() - 1


def relations(samples: Iterable[Sequence[int]], count: int, width: int) -> list[Relation]:
    """Generators of every linear relation that all samples satisfy.

    Each sample gives a value to each of ``count`` columns. The result is in
    echelon form: a relation says something about its last column in terms of
    the columns before it. Where that column is determined, its coefficient is
    1 and it appears in no other relation.
    """
    modulus = 1 << width
    # The relations that hold on the samples seen so far. Before the first
    # sample, that is every combination: the unit vectors generate them all.
    basis = [[int(i == j) for j in range(count)] for i in range(count)]
    for sample in samples:
        values = [sum(c * x for c, x in zip(vector, sample, strict=True)) % modulus for vector in basis]
        broken = [i for i, value in enumerate(values) if value]
        if not broken:
            continue
        pivot = min(broken, key=lambda i: (valuation(values[i]), i))
        power = valuation(values[pivot])
        inverse = pow(values[pivot] >> power, -1, modulus)
        for i in broken:
            if i != pivot:
                factor = (values[i] >> power) * inverse
                basis[i] = [(a - factor * b) % modulus for a, b in zip(basis[i], basis[pivot], strict=True)]
        # Only multiples of the pivot that bring its value to zero survive.
        basis[pivot] = [(a << (width - power)) % modulus for a in basis[pivot]]
    found = []
    for vector in _echelon(basis, width):
        shared = min(valuation(c) for c in vector if c)
        bits = width - shared
        found.append(Relation(tuple((c >> shared) % (1 << bits) for c in vector), bits))
    return found


def _echelon(rows: list[list[int]], width: int) -> list[list[int]]:
    """Rows that generate the same relations, solved for their last column.

    This is Gaussian elimination from the last column to the first. A pivot may
    be a power of two instead of 1. Such a row still says something once it is
    multiplied until the pivot vanishes, so that multiple stays in play.
    """
    modulus = 1 << width

    def without(row: list[int], times: int, pivot: list[int]) -> list[int]:
        return [(a - times * b) % modulus for a, b in zip(row, pivot, strict=True)]

    done: list[list[int]] = []
    for column in reversed(range(len(rows[0]) if rows else 0)):
        holders = [row for row in rows if row[column]]
        if not holders:
            continue
        chosen = min(holders, key=lambda row: valuation(row[column]))
        power = valuation(chosen[column])
        inverse = pow(chosen[column] >> power, -1, modulus)
        pivot = [c * inverse % modulus for c in chosen]
        rows = [without(row, row[column] >> power, pivot) for row in rows if row is not chosen]
        rows.append([(c << (width - power)) % modulus for c in pivot])
        # Bring this column's coefficients in the finished rows close to zero.
        half = 1 << power >> 1
        done = [without(row, (row[column] + half) >> power, pivot) for row in done]
        done.append(pivot)
    return done[::-1]
