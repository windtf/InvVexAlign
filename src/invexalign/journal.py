"""What the solver was asked in a run and what it said, so that no work is done twice.

The search often comes back to a question it has asked before. It then takes the answer
from here. The questions of a proof always go to the solver, whatever the search has asked.

With a file, every question and every answer is written down at once. If that run is
stopped, another one with the same file takes its answers over and goes on from there. It
repeats everything else, which is quick, and so comes to the same questions. That is only
allowed if both runs are about the same thing: the same programs, contract, search and
limits, the same solver with the same options, and the same tool, down to its source. And
an answer only stands for a question that is the same to the letter. If the solver gave up
on it, it is asked again.

Nobody has to trust such a file. Its answers only help to find a proof. Before a verdict rests
on one of them, the solver is asked again, and if it contradicts the file, the run stops. A
recheck has no journal at all.
"""

from __future__ import annotations

import contextlib
import datetime
import fcntl
import functools
import hashlib
import json
import os
import pathlib
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, BinaryIO

SCHEMA = 1


class JournalError(ValueError):
    """The file is not a journal, or it belongs to another question."""


@dataclass(frozen=True)
class Answer:
    status: str
    seconds: float
    detail: str = ""
    values: tuple[int | bool, ...] = ()
    #: The earlier run that got this answer, if it was not this one.
    run: str = ""


@dataclass
class Earlier:
    """A run that has written to the same file before."""

    name: str
    #: How many questions it has settled that no run before it had.
    answers: int = 0
    #: Questions that were on their way when it was stopped.
    open: set[str] = field(default_factory=set)
    #: Its verdict, if it came to one.
    verdict: str = ""

    def to_json(self) -> dict:
        ending = {"verdict": self.verdict} if self.verdict else {"stopped with questions on their way": len(self.open)}
        return {"run": self.name, "answers": self.answers, **ending}


class Journal:
    """The questions of one run, and with a file also those of the runs before it."""

    def __init__(self) -> None:
        self.name = f"{datetime.datetime.now(datetime.UTC).isoformat(timespec='seconds')}, process {os.getpid()}"
        self.earlier: list[Earlier] = []
        #: How many questions have an answer from an earlier run, and how often any answer did for the same question again.
        self.taken_over = self.repeated = 0
        self._known: dict[str, Answer] = {}
        self._used: set[str] = set()
        self._lock = threading.Lock()
        self._file: BinaryIO | None = None

    @property
    def at_hand(self) -> int:
        return len(self._known)

    def keep(self, path: pathlib.Path, about: Mapping[str, Any]) -> None:
        """Write everything to a file from now on. If it is there already, take its answers over, but only if it is about the same thing."""
        about = json.loads(json.dumps(about))
        path.parent.mkdir(parents=True, exist_ok=True)
        file = path.open("a+b")
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            end = self._read(path, about)
        except OSError as problem:
            file.close()
            raise JournalError(f"another run is writing to {path}") from problem
        except JournalError:
            file.close()
            raise
        file.truncate(end)
        self._file = file
        if not end:
            self._write({"journal": SCHEMA, "about": about})
        self._write({"run": self.name})

    def _read(self, path: pathlib.Path, about: Mapping[str, Any]) -> int:
        """Take over what is there. Returns where the last complete line ends."""
        end = 0
        for number, line in enumerate(path.read_bytes().splitlines(keepends=True)):
            entry: Any = None
            with contextlib.suppress(ValueError):
                entry = json.loads(line)
            if number == 0:
                if not isinstance(entry, dict) or entry.get("journal") != SCHEMA or not isinstance(entry.get("about"), dict):
                    raise JournalError(f"{path} is not a journal of this version, so it is left alone")
                if other := differences(entry["about"], about):
                    *most, last = other
                    named = f"{', '.join(most)} and {last}" if most else last
                    raise JournalError(f"{path} belongs to another run: {named} {'are' if most or last.endswith('s') else 'is'} not the same")
            elif not isinstance(entry, dict) or not line.endswith(b"\n") or not self._take(entry):
                break  # the run was stopped while it wrote this
            end += len(line)
        return end

    def _take(self, entry: Mapping[str, Any]) -> bool:
        match entry:
            case {"run": str(name)}:
                self.earlier.append(Earlier(name))
                return True
            case {"asked": str(key)} if self.earlier:
                self.earlier[-1].open.add(key)
                return True
            case {"answered": str(key), "status": str(status), "seconds": float(seconds) | int(seconds)} if self.earlier:
                run, detail, values = self.earlier[-1], entry.get("detail", ""), entry.get("values", [])
                if not isinstance(detail, str) or not isinstance(values, list) or any(type(value) not in (int, bool) for value in values):
                    return False
                run.open.discard(key)
                if status in ("sat", "unsat") and key not in self._known:
                    run.answers += 1
                    self._known[key] = Answer(status, seconds, detail, tuple(values), run.name)
                return True
            case {"verdict": str(verdict)} if self.earlier:
                self.earlier[-1].verdict = verdict
                return True
        return False

    def _write(self, entry: Mapping[str, Any]) -> None:
        if self._file is not None:
            self._file.write(json.dumps(entry).encode() + b"\n")
            self._file.flush()

    def recall(self, key: str, proof: bool) -> Answer | None:
        """The answer to a question, if it is known. A proof only takes over answers that an earlier run got for its own proof."""
        with self._lock:
            answer = self._known.get(key)
            if answer is None or (proof and not answer.run):
                self._write({"asked": key})
                return None
            if answer.run and key not in self._used:
                self.taken_over += 1
                self._used.add(key)
            else:
                self.repeated += 1
            return answer

    def note(self, key: str, answer: Answer) -> None:
        with self._lock:
            if answer.status in ("sat", "unsat"):
                self._known[key] = answer
            about = {"detail": answer.detail} if answer.detail else {}
            about |= {"values": list(answer.values)} if answer.values else {}
            self._write({"answered": key, "status": answer.status, "seconds": round(answer.seconds, 4), **about})

    def close(self, verdict: str = "") -> None:
        """The run has come to its end, or to a point where it cannot go on. Then it has no verdict."""
        with self._lock:
            if verdict:
                self._write({"verdict": verdict})
            if self._file is not None:
                self._file.close()
                self._file = None


def digest(path: str | os.PathLike[str]) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


@functools.cache
def source_digest() -> str:
    """Identifies this tool by every file of the package. A version number says too little while it is being changed."""
    package = pathlib.Path(__file__).resolve().parent
    files = sorted(p for p in package.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    listed = "".join(f"{digest(p)}  {p.relative_to(package.parent).as_posix()}\n" for p in files)
    return hashlib.sha256(listed.encode()).hexdigest()


def key(*parts: str) -> str:
    """Names a question by everything that decides its answer."""
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()


def differences(theirs: Mapping[str, Any], ours: Mapping[str, Any]) -> list[str]:
    """The names of the things in which two runs differ."""
    return [f"the {name}" for name in dict.fromkeys((*ours, *theirs)) if theirs.get(name) != ours.get(name)]


__all__ = ["Answer", "Earlier", "Journal", "JournalError", "differences", "digest", "key", "source_digest"]
