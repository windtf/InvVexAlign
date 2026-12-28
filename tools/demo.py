#!/usr/bin/env python3
"""The final demonstration that the brief asks for, in about a minute.

    make demo

Every step is an ordinary ``aligncheck`` command. This script prints the command,
shows what it says, and stops if the answer is not the one it should be. The
evidence stays in runs/.
"""

from __future__ import annotations

import json
import os
import pathlib
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap

ROOT = pathlib.Path(__file__).resolve().parents[1]

PROVED, DIFFERS, UNDECIDED = 0, 1, 2


def step(title: str, text: str) -> None:
    print(f"\n\n{title}\n{'=' * len(title)}\n")
    say(text)


def say(text: str) -> None:
    print(textwrap.fill(" ".join(text.split()), 88), flush=True)


def aligncheck(command: str, *, status: int = 0) -> None:
    """Run a command as a user would, and insist on its exit status."""
    print(f"\n$ aligncheck {command}", flush=True)
    done = subprocess.run([sys.executable, "-m", "invexalign.cli", *shlex.split(command)], cwd=ROOT)
    if done.returncode != status:
        sys.exit(f"demo: expected exit status {status}, not {done.returncode}")


def read(name: str) -> dict:
    return json.loads((ROOT / "runs" / name).read_text())


def explain_loop(run: str) -> None:
    """Show the edge that covers the loop, and say what it means."""
    alignment, index = read(f"{run}/alignment.json"), read(f"{run}/obligations/index.json")
    loops = [e for e in alignment["edges"] if e["from"] == e["to"]]
    assert len(loops) == 1, "the example has one loop"
    loop = loops[0]
    aligncheck(f"explain runs/{run} --edge {loop['name']}")
    left, right = ({1: "once", 2: "twice"}[len(loop[side]) - 1] for side in ("left", "right"))
    about = [o for o in index["obligations"] if o["about"].get("edge") == loop["name"]]
    print()
    say(f"""
        This edge goes from {loop["from"]} back to {loop["to"]}. The left function goes round its loop {left} while the right one goes round
        {right}, so both flip the same eight bytes. No one told the tool that ratio. It saw it {loop["times seen"]} times in its own test runs.
    """)
    print()
    say(f"""
        The test runs only suggest the edge. The proof starts from every pair of states that satisfies the facts at {loop["from"]}, runs these
        two paths, and asks Bitwuzla for a state after which a fact is lost, a byte outside the buffer has changed or the number of words left has
        not fallen. There are {len(about)} such questions about this edge and all came back unsat: there is no such state. So the facts hold after
        any number of rounds, and the loop ends.
    """)


def recheck_alone(run: str) -> None:
    """Recheck a bundle with the tool's own code, Bitwuzla and nothing else."""
    solver = ROOT / ".tools" / "bitwuzla" / "bin" / "bitwuzla"
    with tempfile.TemporaryDirectory(prefix="only-the-checker-") as name:
        folder = pathlib.Path(name)
        shutil.copytree(ROOT / "src" / "invexalign", folder / "invexalign", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "runs" / run, folder / run)
        shutil.copy2(solver, folder / "bitwuzla")
        # -S leaves out every installed package, angr and Z3 among them.
        python = [sys.executable, "-S"]
        settings = {"PATH": os.defpath, "PYTHONPATH": name, "INVEXALIGN_BITWUZLA": str(folder / "bitwuzla")}
        for package in ("angr", "z3"):
            if subprocess.run([*python, "-c", f"import {package}"], cwd=folder, env=settings, capture_output=True).returncode == 0:
                sys.exit(f"demo: {package} should not be importable here")
        print(f"\n$ ls\n{'  '.join(sorted(p.name for p in folder.iterdir()))}")
        print(f"\n$ python3 -S -m invexalign.cli recheck {run}", flush=True)
        if subprocess.run([*python, "-m", "invexalign.cli", "recheck", run], cwd=folder, env=settings).returncode != 0:
            sys.exit("demo: the bundle was rejected")


def main() -> int:
    step(
        "1. Prove both pairs with Bitwuzla",
        """flip_words inverts an array one 32-bit word at a time. flip_pairs inverts an odd first word and then two words at once. The case files name
        the functions, their arguments and the buffer. They do not say how the loops line up.""",
    )
    aligncheck("verify cases/bitflip-x86.toml --out runs/bitflip-x86", status=PROVED)
    aligncheck("verify cases/bitflip-cross.toml --solver bitwuzla --out runs/bitflip-cross", status=PROVED)

    step(
        "2. Explain the loop edge it learned",
        "One edge of the graph stands for all rounds of both loops. Here it is, next to rows of a test run that shows it.",
    )
    explain_loop("bitflip-cross")

    step(
        "3. Replay a real mismatch",
        """This mutant advances its pointer correctly but flips only the low half of each pair. The verdict needs an input that shows the difference from
        function entry. The second command runs that input again, also in an emulator that knows nothing of the lifter.""",
    )
    aligncheck("verify cases/wrong-mask.toml --out runs/wrong-mask", status=DIFFERS)
    aligncheck("replay runs/wrong-mask/counterexample.json")

    step(
        "4. An unknown caused by incomplete coverage",
        """The functions are the correct ones again, but the tool only gets test runs of even lengths and may not learn from its failures. Its graph has
        no path for an odd first word. The tests all pass, and the coverage check still finds the gap.""",
    )
    aligncheck("verify cases/even-only.toml --out runs/even-only", status=UNDECIDED)

    step(
        "5. Recheck a proof without angr or Z3",
        """A folder with the checker's own source, the Bitwuzla program and one proof bundle. Python runs without any installed package. CI does the same
        on a second machine that never had angr.""",
    )
    recheck_alone("bitflip-cross")
    print("\nEvery step gave the expected answer. The evidence is in runs/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
