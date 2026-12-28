"""Running Bitwuzla, one fresh process per query.

The answer is read from what the solver prints, never from its exit code:
Bitwuzla exits with 0 for sat, unsat and unknown alike. Anything other than a
clean ``sat`` or ``unsat`` leaves the question open.
"""

from __future__ import annotations

import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from .smtlib import Assertion, parse, script, value_of
from .terms import Term

PINNED_BITWUZLA = "0.11.1"
SAT, UNSAT, UNKNOWN, ERROR = "sat", "unsat", "unknown", "error"

_ROOT = pathlib.Path(__file__).resolve().parents[2]


class SolverMissing(RuntimeError):
    """There is no usable proof solver, so no verdict can be given."""


@dataclass(frozen=True)
class Answer:
    status: str
    seconds: float
    detail: str = ""
    values: tuple[int | bool, ...] = ()


@dataclass(frozen=True)
class Budget:
    """Resource limits. They can turn an answer into unknown, never change it."""

    timeout_ms: int = 60_000
    memory_mb: int = 4096


@dataclass
class Solver:
    """A command-line SMT solver that reads one SMT-LIB file."""

    name: str
    path: str
    version: str
    options: tuple[str, ...] = ()
    limits: tuple[str, str] = ("", "")
    calls: int = field(default=0, compare=False)
    seconds: float = field(default=0.0, compare=False)

    def run_file(self, path: str | os.PathLike[str], budget: Budget) -> Answer:
        command = [self.path, *self.options]
        time_flag, memory_flag = self.limits
        if time_flag:
            command.append(time_flag.format(ms=budget.timeout_ms, s=max(1, budget.timeout_ms // 1000)))
        if memory_flag:
            command.append(memory_flag.format(mb=budget.memory_mb))
        command.append(os.fspath(path))
        started = time.perf_counter()
        try:
            # The solver has its own clock. This one catches a solver that ignores it.
            done = subprocess.run(command, capture_output=True, text=True, timeout=budget.timeout_ms / 1000 + 10)
        except subprocess.TimeoutExpired:
            answer = Answer(UNKNOWN, time.perf_counter() - started, "the solver did not stop at its time limit")
        except OSError as problem:
            answer = Answer(ERROR, time.perf_counter() - started, str(problem))
        else:
            answer = self._read(done, time.perf_counter() - started, budget)
        self.calls += 1
        self.seconds += answer.seconds
        return answer

    @staticmethod
    def _read(done: subprocess.CompletedProcess[str], seconds: float, budget: Budget) -> Answer:
        output, complaint = done.stdout.strip(), done.stderr.strip()
        first, _, rest = output.partition("\n")
        if "error" in complaint.lower() or "error" in output.lower():
            return Answer(ERROR, seconds, (complaint or output)[:400])
        if first == UNKNOWN:
            limit = seconds * 1000 >= budget.timeout_ms * 0.9
            return Answer(UNKNOWN, seconds, f"time limit of {budget.timeout_ms} ms" if limit else "solver gave up")
        if first not in (SAT, UNSAT) or done.returncode != 0:
            return Answer(ERROR, seconds, f"exit code {done.returncode} after printing {output[:200]!r} {complaint[:200]}".rstrip())
        if first == UNSAT or not rest.strip():
            return Answer(first, seconds)
        return Answer(first, seconds, values=tuple(value_of(pair[1]) for pair in parse(rest)[0]))

    def run_text(self, text: str, budget: Budget) -> Answer:
        with tempfile.TemporaryDirectory(prefix="invexalign-") as folder:
            path = pathlib.Path(folder) / "query.smt2"
            path.write_text(text)
            return self.run_file(path, budget)

    def check(self, assertions: Sequence[Assertion], budget: Budget, want: Sequence[Term] = ()) -> Answer:
        return self.run_text(script(assertions, want=want), budget)


def in_parallel(jobs: int, function, items: Iterable) -> list:
    """Apply a function to every item with a few worker threads, in order."""
    items = list(items)
    if jobs <= 1 or len(items) <= 1:
        return [function(item) for item in items]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return list(pool.map(function, items))


def _version(path: str) -> str:
    try:
        text = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired) as problem:
        raise SolverMissing(f"{path} does not run: {problem}") from problem
    match = re.search(r"\d+\.\d+(?:\.\d+)*(?:-\w+)?", text)
    return match[0] if match else text.strip()


def _find(name: str, variable: str, bundled: pathlib.Path) -> str | None:
    if chosen := os.environ.get(variable):
        return chosen
    if bundled.is_file():
        return str(bundled)
    return shutil.which(name)


def find_bitwuzla(path: str | None = None, *, any_version: bool = False) -> Solver:
    """Locate Bitwuzla: an explicit path, ``INVEXALIGN_BITWUZLA``, ``.tools``, then PATH."""
    chosen = path or _find("bitwuzla", "INVEXALIGN_BITWUZLA", _ROOT / ".tools" / "bitwuzla" / "bin" / "bitwuzla")
    if chosen is None or not (os.path.isfile(chosen) or shutil.which(chosen)):
        where = f" at {chosen}" if chosen else ""
        raise SolverMissing(f"Bitwuzla not found{where}. Run `make solver`, or set INVEXALIGN_BITWUZLA to its path.")
    version = _version(chosen)
    if version != PINNED_BITWUZLA and not any_version:
        raise SolverMissing(
            f"{chosen} is Bitwuzla {version}, but this project is pinned to {PINNED_BITWUZLA}. Run `make solver`, or pass --any-solver-version to accept it."
        )
    # Not --time-limit: after a parse error, 0.11.1 waits out that limit and then
    # reports "unknown" with exit code 0. Each file has one query, so the limit
    # per query is as good.
    return Solver("bitwuzla", chosen, version, limits=("--time-limit-per={ms}", "--memory-limit={mb}"))


def find_z3(path: str | None = None) -> Solver:
    """Locate Z3, which is only ever used to double-check Bitwuzla."""
    chosen = path or _find("z3", "INVEXALIGN_Z3", _ROOT / ".venv" / "bin" / "z3")
    if chosen is None:
        raise SolverMissing("Z3 was requested as a second solver but is not installed.")
    return Solver("z3", chosen, _version(chosen), limits=("-T:{s}", "-memory:{mb}"))
