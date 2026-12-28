"""Semantic program alignment for machine code, checked with Bitwuzla.

The package has two halves. Everything outside :mod:`invexalign.lift` uses only
the standard library: terms, SMT-LIB, the alignment graph, the invariant
learner, the proof rules and the recheck tool. :mod:`invexalign.lift` is the
only place that knows about angr.
"""

__version__ = "0.1.0"
