"""The commands that the tests for the second review run, each as a new process, with its exit status and what it said."""

import dataclasses
import functools
import hashlib
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
#: The two ways to check a bundle. The first has only Python's standard library and the solver, and the second lifts the programs again.
CLEAN, FULL = "clean", "full"


def digest(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


@dataclasses.dataclass(frozen=True)
class Ran:
    """A command that has ended."""

    command: str
    status: int
    said: str
    process: int
    #: What was changed on purpose while it ran, one entry for each time.
    changed: list = dataclasses.field(default_factory=list)

    @property
    def first(self):
        return self.said.splitlines()[0].strip() if self.said else ""


def ran(*arguments, clean=False, contradict="", log=None):
    """Run ``aligncheck`` as a new process. A clean one has no packages besides Python's own.

    With ``contradict``, the native engine contradicts itself there. ``contradiction/sitecustomize.py`` says how.
    """
    command = [sys.executable, *(["-S"] if clean else []), "-m", "invexalign.cli", *map(str, arguments)]
    around, more = {**os.environ, "PYTHONPATH": str(ROOT / "src")}, {}
    if contradict:
        more = {"INVEXALIGN_CONTRADICT": contradict, "INVEXALIGN_CONTRADICT_LOG": str(log)}
        around |= {"PYTHONPATH": f"{ROOT / 'src'}:{ROOT / 'tests' / 'contradiction'}", **more}
    with subprocess.Popen(command, cwd=ROOT, env=around, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
        said = "".join(process.communicate())
    path = "PYTHONPATH=src:tests/contradiction" if contradict else "PYTHONPATH=src"
    shown = " ".join([path, *(f"{name}={value!r}" for name, value in more.items()), "python", *command[1:]]).replace(f"{ROOT}/", "")
    changed = [json.loads(line) for line in pathlib.Path(log).read_text().splitlines()] if contradict and pathlib.Path(log).exists() else []
    return Ran(shown, process.returncode, said, process.pid, changed)


@functools.cache
def rechecked(bundle, case, mode):
    """One of the two commands of the review, for a stored bundle and a case file that stands outside it. Each runs once."""
    return ran("recheck", ROOT / bundle, "--case", ROOT / case, *(["--regenerate"] if mode == FULL else []), clean=mode == CLEAN)
