"""T09 and T11: only a clean answer from the pinned solver counts as one."""

import os
import stat

import pytest

from invexalign.smt import solver
from invexalign.smt.solver import ERROR, SAT, UNKNOWN, UNSAT, Budget, Solver, SolverMissing, find_bitwuzla

HARD = """(set-logic QF_BV)
(declare-const a (_ BitVec 64))(declare-const b (_ BitVec 64))
(assert (= (bvmul a b) #x7fffffffffffffe7))
(assert (bvugt a #x0000000000000001))(assert (bvugt b #x0000000000000001))
(assert (bvult a #x00000000ffffffff))(assert (bvult b #x0000000100000000))
(check-sat)
"""


def fake(tmp_path, body, name="solver"):
    path = tmp_path / name
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return Solver("fake", str(path), "0")


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ("echo unsat", UNSAT),
        ("echo sat", SAT),
        ("echo unknown", UNKNOWN),
        ("echo unsat; exit 1", ERROR),
        ("echo unsat; echo '[error] out of memory' >&2", ERROR),
        ("echo '(error \"line 3\")'; echo unsat", ERROR),
        ("exit 0", ERROR),
        ("exit 20", ERROR),
        ("kill -SEGV $$", ERROR),
        ("echo unsatisfied", ERROR),
    ],
)
def test_reading_the_answer(tmp_path, body, status):
    assert fake(tmp_path, body).run_text("(check-sat)", Budget()).status == status


def test_a_solver_that_ignores_its_time_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(solver, "GRACE", 0.2)
    answer = fake(tmp_path, "exec sleep 5").run_text("", Budget(timeout_ms=1))
    assert answer.status == UNKNOWN and "time limit" in answer.detail


def test_it_measures_the_memory_of_the_solver_and_not_its_own(tmp_path):
    ballast = bytearray(200 << 20)
    small, large = fake(tmp_path, "sleep 0.2; echo sat"), fake(tmp_path, "exec python3 -c 'b = bytearray(90 << 20); import time; time.sleep(0.3)'", "large")
    small.run_text("", Budget())
    large.run_text("", Budget())
    assert 0 < small.peak_mb < 40 and 90 <= large.peak_mb < 160 < solver.peak_memory(os.getpid())
    assert len(ballast) and solver.peak_memory(2**30) == 0


def test_time_limit(bitwuzla):
    answer = bitwuzla.run_text(HARD, Budget(timeout_ms=200))
    assert answer.status == UNKNOWN and "200 ms" in answer.detail


def test_malformed_input_is_an_error_not_an_answer(bitwuzla):
    """Promptly, too: see find_bitwuzla for a time limit that would hide it."""
    assert bitwuzla.run_text("(set-logic QF_BV)(assert (= #b1 #b10))(check-sat)", Budget()).status == ERROR
    assert bitwuzla.run_text("", Budget()).status == ERROR
    assert bitwuzla.run_text("(set-logic QF_BV)(assert (= #b1 #b10))(check-sat)", Budget()).seconds < 5


def test_a_missing_or_different_solver_gives_a_clear_error(tmp_path, monkeypatch):
    with pytest.raises(SolverMissing, match="not found"):
        find_bitwuzla(str(tmp_path / "nothing"))
    other = fake(tmp_path, "echo 0.5.0").path
    with pytest.raises(SolverMissing, match=r"pinned to 0\.11\.1"):
        find_bitwuzla(other)
    assert find_bitwuzla(other, any_version=True).version == "0.5.0"
    monkeypatch.setenv("INVEXALIGN_BITWUZLA", other)
    with pytest.raises(SolverMissing, match="pinned"):
        find_bitwuzla()
