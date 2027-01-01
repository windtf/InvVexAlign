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
import threading
import time
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace

from .journal import Answer, Journal, key
from .smtlib import Assertion, parse, script, value_of
from .terms import Term

PINNED_BITWUZLA = "0.11.1"
SAT, UNSAT, UNKNOWN, ERROR = "sat", "unsat", "unknown", "error"

#: Seconds a solver may run over its own time limit before it is stopped.
GRACE = 10.0

_ROOT = pathlib.Path(__file__).resolve().parents[2]


class SolverMissing(RuntimeError):
    """There is no usable proof solver, so no verdict can be given."""


@dataclass(frozen=True)
class Budget:
    """Resource limits. They can turn an answer into unknown, never change it."""

    timeout_ms: int = 60_000
    memory_mb: int = 4096

    def grown(self, times: int) -> Budget:
        """As many times as much time, but no more memory, because that is what the machine has."""
        return replace(self, timeout_ms=self.timeout_ms * times)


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
    #: The most memory that one process was seen to use, or 0 if that is not known.
    peak_mb: int = field(default=0, compare=False)
    #: What has been asked before. Without one, every question goes to the solver.
    journal: Journal | None = field(default=None, compare=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, compare=False, repr=False)

    def run_file(self, path: str | os.PathLike[str], budget: Budget) -> Answer:
        command = [self.path, *self.options]
        time_flag, memory_flag = self.limits
        if time_flag:
            command.append(time_flag.format(ms=budget.timeout_ms, s=max(1, budget.timeout_ms // 1000)))
        if memory_flag:
            command.append(memory_flag.format(mb=budget.memory_mb))
        command.append(os.fspath(path))
        started = time.perf_counter()
        memory = 0
        try:
            with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
                output, complaint, memory = _outcome(process, started + budget.timeout_ms / 1000 + GRACE)
        except subprocess.TimeoutExpired:
            answer = Answer(UNKNOWN, time.perf_counter() - started, "the solver did not stop at its time limit")
        except OSError as problem:
            answer = Answer(ERROR, time.perf_counter() - started, str(problem))
        else:
            answer = self._read(output.strip(), complaint.strip(), process.returncode, time.perf_counter() - started, budget)
        with self._lock:
            self.calls += 1
            self.seconds += answer.seconds
            self.peak_mb = max(self.peak_mb, memory)
        return answer

    @staticmethod
    def _read(output: str, complaint: str, code: int, seconds: float, budget: Budget) -> Answer:
        first, _, rest = output.partition("\n")
        if "error" in complaint.lower() or "error" in output.lower():
            return Answer(ERROR, seconds, (complaint or output)[:400])
        if first == UNKNOWN:
            limit = seconds * 1000 >= budget.timeout_ms * 0.9
            return Answer(UNKNOWN, seconds, f"time limit of {budget.timeout_ms} ms" if limit else "solver gave up")
        if first not in (SAT, UNSAT) or code != 0:
            return Answer(ERROR, seconds, f"exit code {code} after printing {output[:200]!r} {complaint[:200]}".rstrip())
        if first == UNSAT or not rest.strip():
            return Answer(first, seconds)
        return Answer(first, seconds, values=tuple(value_of(pair[1]) for pair in parse(rest)[0]))

    def run_text(self, text: str, budget: Budget, proof: bool = False) -> Answer:
        """The answer to one question. For a ``proof``, an earlier answer to the same question of the search will not do."""
        if self.journal is None:
            return self._ask(text, budget)
        name = self.name_of(text, budget, proof)
        if (known := self.journal.recall(name, proof)) is not None:
            return known
        answer = self._ask(text, budget)
        self.journal.note(name, answer)
        return answer

    def ask_again(self, text: str, budget: Budget) -> Answer:
        """What the solver itself says now, whatever the journal has. A verdict needs this."""
        answer = self._ask(text, budget)
        if self.journal is not None:
            self.journal.note(self.name_of(text, budget, proof=True), answer)
        return answer

    def name_of(self, text: str, budget: Budget, proof: bool) -> str:
        """The name of a question in a journal. Only the same question to the same solver has it."""
        return key(self.name, self.version, *self.options, f"{budget.timeout_ms} ms, {budget.memory_mb} MB", "proof" if proof else "search", text)

    def _ask(self, text: str, budget: Budget) -> Answer:
        with tempfile.TemporaryDirectory(prefix="invexalign-") as folder:
            path = pathlib.Path(folder) / "query.smt2"
            path.write_text(text)
            return self.run_file(path, budget)

    def check(self, assertions: Sequence[Assertion], budget: Budget, want: Sequence[Term] = ()) -> Answer:
        return self.run_text(script(assertions, want=want), budget)


def _outcome(process: subprocess.Popen[str], deadline: float) -> tuple[str, str, int]:
    """What a process prints, and the most memory it was seen to use, in MB.

    The solver has its own clock. The deadline is for one that ignores it.
    """
    pause, memory = 0.005, 0
    while True:
        try:
            return *process.communicate(timeout=pause), memory
        except subprocess.TimeoutExpired:
            memory = max(memory, peak_memory(process.pid))
            if time.perf_counter() > deadline:
                process.kill()
                raise
            pause = min(2 * pause, 0.05)


def peak_memory(pid: int) -> int:
    """The most memory a running process has used so far, in MB, or 0 if Linux does not say.

    The usage that the system reports for a finished child will not do: it
    counts what this program used itself just before it started the child.
    """
    try:
        status = pathlib.Path(f"/proc/{pid}/status").read_text()
    except OSError:
        return 0
    found = re.search(r"^VmHWM:\s+(\d+) kB", status, re.MULTILINE)
    return round(int(found[1]) / 1024) if found else 0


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
