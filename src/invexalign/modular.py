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

    Each sample gives a value to each of ``count`` columns. Columns are listed
    in order of preference: a relation expresses a later column through earlier
    ones where it can.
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
    _shorten(basis, width)
    found = []
    for vector in basis:
        if any(vector):
            shared = min(valuation(c) for c in vector if c)
            bits = width - shared
            found.append(Relation(tuple((c >> shared) % (1 << bits) for c in vector), bits))
    return found


def _shorten(basis: list[list[int]], width: int) -> None:
    """Make coefficients small by adding multiples of the partial relations.

    If ``n + i`` is known to be even, then ``p = b + 4*i`` and
    ``p = b + (4 + 2**63)*i + 2**63*n`` say the same thing. Prefer the first.
    """
    modulus = 1 << width
    for home, partial in enumerate(basis):
        step = partial[home]
        if step < 2 or any(c % step for c in partial):
            continue
        for i, vector in enumerate(basis):
            if i != home:
                times = (vector[home] + step // 2) // step
                basis[i] = [(a - times * b) % modulus for a, b in zip(vector, partial, strict=True)]
