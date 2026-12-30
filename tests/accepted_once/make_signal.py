"""Wrote ``signal-x86`` with the code of commit 6879945, which took a fault on one side for a difference.

    git worktree add --detach /tmp/before 6879945
    cp tests/accepted_once/make_signal.py /tmp/before/tests/
    cd /tmp/before && PYTHONPATH=src:tests python tests/make_signal.py FOLDER

Both functions copy sixteen bytes. One of them needs a source that is aligned.
"""

import json
import pathlib
import sys

from building import ROOT, X86, described

from invexalign import bundle
from invexalign.case import from_mapping
from invexalign.recheck import recheck
from invexalign.run import run
from invexalign.solver import find_bitwuzla

PLACES = {"P": "rdi", "Q": "rsi"}


def main(folder):
    sides = ((X86, "faults.so", name) for name in ("copy", "copy_from_anywhere"))
    data = described(*sides, dict.fromkeys(PLACES, 64), [], profile="historical")
    data["left"]["arguments"] = data["right"]["arguments"] = PLACES
    case, solver, engines = from_mapping(data, ROOT), find_bitwuzla(), ("lifted", "unicorn", "native")
    bundle.write(run(case, solver, engines=engines), case, folder)
    # Name the binaries as they are called in this repository, wherever this runs.
    path, sealed = folder / "case.json", json.loads((folder / "manifest.json").read_text())
    path.write_text(path.read_text().replace(f"{ROOT}/", ""))
    sealed["files"]["case.json"] = bundle.digest(path)
    (folder / "manifest.json").write_text(json.dumps(sealed, indent=1) + "\n")
    print(recheck(folder, solver, engines=engines))


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
