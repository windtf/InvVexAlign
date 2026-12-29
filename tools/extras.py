#!/usr/bin/env python3
"""Install the package with one extra at a time, and do what that extra is for.

    python3 tools/extras.py [EXTRA...]     default: every extra, and the package without any

Each environment is new. It gets the package as a wheel, and from requirements.lock those
packages that the extra leads to, by their digests. Nothing else is there, so an import that no
extra declares fails here even though it works in .venv, which has everything. The commands run
in an empty folder, and the only thing they take from this checkout is what they are given.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Sequence

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
OURS = "invexalign (pyproject.toml)"
#: The package without any extra.
ALONE = "nothing"
#: Runs both functions of a difference on the processor, and says which of them it could watch.
WATCH = """
import pathlib, sys
from invexalign import bundle, replay
for run in replay.rerun(bundle.read(pathlib.Path(sys.argv[1])), ("native",)).replays:
    print(f"the {run.side} function was {'watched' if run.watched else 'not watched: ' + run.detail}")
"""


def locked() -> dict[str, tuple[str, set[str]]]:
    """The entries of requirements.lock by package: the text, and which packages it is there for."""
    found = {}
    for entry in re.split(r"\n(?=\S)", (ROOT / "requirements.lock").read_text()):
        if match := re.match(r"([\w.-]+)==", entry):
            _, _, via = entry.partition("# via")
            found[match[1]] = entry, {line.strip(" #") for line in via.splitlines() if line.strip(" #")}
    return found


def needed(extra: str) -> list[str]:
    """What the extra asks for, and everything that this asks for in turn."""
    entries = locked()
    chosen = {re.match(r"[\w.-]+", line)[0].lower() for line in PROJECT["optional-dependencies"].get(extra, [])}  # type: ignore[index]
    if unknown := chosen - entries.keys():
        raise SystemExit(f"extras: requirements.lock has no {', '.join(sorted(unknown))}")
    while more := {name for name, (_, via) in entries.items() if via & chosen} - chosen:
        chosen |= more
    return sorted(chosen)


class Environment:
    """A new virtual environment with one extra in it."""

    def __init__(self, extra: str, wheel: pathlib.Path, folder: pathlib.Path):
        self.extra, self.folder, self.bin = extra, folder / "work", folder / "venv" / "bin"
        self.folder.mkdir(parents=True)
        entries, packages = locked(), needed(extra)
        subprocess.run([sys.executable, "-m", "venv", str(folder / "venv")], check=True)
        pip = [str(self.bin / "python"), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-deps"]
        if packages:
            (folder / "requirements.txt").write_text("\n".join(entries[name][0] for name in packages) + "\n")
            subprocess.run([*pip, "--require-hashes", "--requirement", str(folder / "requirements.txt")], check=True)
        subprocess.run([*pip, str(wheel)], check=True)
        # The lock file says why each package is there. If a reason were missing, something would be missing here.
        subprocess.run([str(self.bin / "python"), "-m", "pip", "check", "--disable-pip-version-check"], check=True, stdout=subprocess.DEVNULL)

    def expect(self, status: int, words: str, *command: str) -> None:
        """Run a command of this environment, and hold its exit status and its output against what they should be."""
        program = {"aligncheck": [str(self.bin / "aligncheck")], "python": [str(self.bin / "python")]}[command[0]]
        solver = str(ROOT / ".tools" / "bitwuzla" / "bin" / "bitwuzla")
        clean = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(self.folder), "INVEXALIGN_BITWUZLA": solver}
        done = subprocess.run([*program, *command[1:]], cwd=self.folder, env=clean, capture_output=True, text=True)
        said = done.stdout + done.stderr
        if done.returncode != status or words not in said:
            what = f"{' '.join(command)} gave exit status {done.returncode}, not {status}, or did not say {words!r}"
            raise SystemExit(f"extras: with {self.extra}, {what}:\n{said[-3000:]}")
        print(f"  $ {' '.join(command).replace(f'{ROOT}/', '')}\n    exit status {status}, {next(line for line in said.splitlines() if words in line)[:140]}")


def use(environment: Environment, difference: pathlib.Path) -> None:
    """The work that an extra is there for. ``difference`` is where ``lift`` leaves a difference for ``emulate``."""
    proof = str(ROOT / "proofs" / "bitflip-cross")
    match environment.extra:
        case "nothing":
            environment.expect(0, "ACCEPTED: EQUIVALENT", "aligncheck", "recheck", proof)
            environment.expect(3, "lift", "aligncheck", "verify", str(ROOT / "cases" / "bitflip-cross.toml"))
        case "lift":
            environment.expect(0, "EQUIVALENT", "aligncheck", "verify", str(ROOT / "cases" / "bitflip-cross.toml"), "--out", "proof")
            environment.expect(0, "lifted again", "aligncheck", "recheck", "proof", "--regenerate")
            # Without an engine of its own, this environment cannot confirm a difference.
            environment.expect(2, "UNKNOWN", "aligncheck", "verify", str(ROOT / "cases" / "wrong-mask-cross.toml"), "--out", str(difference))
        case "emulate":
            environment.expect(0, "reproduced", "aligncheck", "replay", str(difference / "counterexample.json"))
            # The x86-64 function also runs on this processor, and the list of its loads and stores needs Capstone.
            environment.expect(0, "left function was watched", "python", "-c", WATCH, str(difference))
        case "parity":
            environment.expect(0, "manifest", "python", str(ROOT / "parity" / "manifest.py"), "--check")
        case "binding":
            environment.expect(0, "different", "python", str(ROOT / "tools" / "binding" / "compare.py"), proof)
        case "dev":
            environment.expect(0, "ruff", "python", "-m", "ruff", "--version")
            environment.expect(0, "pytest", "python", "-m", "pytest", "--version")


def main(arguments: Sequence[str] | None = None) -> int:
    every = [ALONE, *PROJECT["optional-dependencies"]]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("extras", nargs="*", metavar="EXTRA", help=f"any of {', '.join(every)}")
    chosen = parser.parse_args(arguments).extras or every
    if unknown := set(chosen) - set(every):
        parser.error(f"there is no extra {', '.join(sorted(unknown))}")
    if "emulate" in chosen:
        chosen = {*chosen, "lift"}  # it makes the difference that is replayed
    with tempfile.TemporaryDirectory(prefix="extras-") as scratch:
        folder = pathlib.Path(scratch)
        build = [sys.executable, "-m", "pip", "wheel", "--quiet", "--disable-pip-version-check", "--no-deps", "--no-build-isolation"]
        # Building leaves files next to the sources, so it gets a copy of them.
        source = folder / "source"
        shutil.copytree(ROOT / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
        for name in ("pyproject.toml", "README.md"):
            shutil.copy(ROOT / name, source)
        subprocess.run([*build, "--wheel-dir", scratch, str(source)], check=True)
        [wheel] = folder.glob("*.whl")
        for extra in sorted(chosen, key=every.index):
            began = time.perf_counter()
            environment = Environment(extra, wheel, folder / extra)
            print(f"{extra}: {len(needed(extra))} packages, installed in {time.perf_counter() - began:.0f} s", flush=True)
            use(environment, folder / "difference")
    print(f"extras: {len(chosen)} of {len(chosen)} environments do their work")
    return 0


if __name__ == "__main__":
    sys.exit(main())
