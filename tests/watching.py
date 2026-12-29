"""Runs the command line tool in a process of its own, and says which files it opened, which folders it listed and which programs it started."""

import json
import pathlib
import subprocess
import sys

from building import ROOT

from invexalign.solver import find_bitwuzla

SOURCE = ROOT / "src" / "invexalign"
SCRIPT = """
import json, sys
seen = set()
def note(event, arguments):
    if event in ("open", "os.listdir", "os.scandir") and isinstance(arguments[0], (str, bytes)):
        seen.add((event, arguments[0] if isinstance(arguments[0], str) else arguments[0].decode()))
    if event == "subprocess.Popen":
        seen.add((event, str(arguments[0])))
sys.addaudithook(note)
from invexalign.cli import main
status = main(sys.argv[2:])
found = sorted(seen)
with open(sys.argv[1], "w") as report:
    json.dump(found, report)
sys.exit(status)
"""


def of_the_project(folder: pathlib.Path, *arguments: str) -> tuple[subprocess.CompletedProcess, set[pathlib.Path]]:
    """What a command says, and all files of this repository that it opens, apart from the tool itself.

    It may list no folder of the repository but those of its own source, and start no program but the solver.
    """
    report = folder / "seen.json"
    done = subprocess.run([sys.executable, "-c", SCRIPT, str(report), *arguments], cwd=folder, capture_output=True, text=True)
    seen = [(event, (folder / path).resolve()) for event, path in json.loads(report.read_text())]
    ours = [(event, path) for event, path in seen if path.is_relative_to(ROOT) and not path.is_relative_to(ROOT / ".venv") and not path.is_relative_to(SOURCE)]
    assert {path for event, path in ours if event in ("os.listdir", "os.scandir")} <= {ROOT / "src"}
    assert {path.name for event, path in seen if event == "subprocess.Popen"} <= {pathlib.Path(find_bitwuzla().path).name}
    return done, {path for event, path in ours if event == "open"}
