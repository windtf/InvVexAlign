"""T09 and T11: only a clean answer from the pinned solver counts as one."""

import stat

import pytest

from invexalign.solver import ERROR, SAT, UNKNOWN, UNSAT, Budget, Solver, SolverMissing, find_bitwuzla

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
    import subprocess

    real = subprocess.run
    monkeypatch.setattr(subprocess, "run", lambda *a, timeout, **k: real(*a, timeout=0.2, **k))
    answer = fake(tmp_path, "exec sleep 5").run_text("", Budget(timeout_ms=1))
    assert answer.status == UNKNOWN and "time limit" in answer.detail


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
