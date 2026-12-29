"""Wrote ``waived-x86`` with the code of commit 6879945, for which a result in one byte of rbx gave up the whole register.

    git worktree add --detach /tmp/before 6879945
    cp -r fixtures/build/x86_64/places.so /tmp/before/fixtures/build/x86_64/
    cp tests/accepted_once/make_waived.py /tmp/before/tests/
    cd /tmp/before && PYTHONPATH=src:tests python tests/make_waived.py FOLDER

Both functions return a byte, one of them in bl. That one puts zeros into the rest of rbx, which its caller wants back.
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


def main(folder):
    sides = ((X86, "places.so", name) for name in ("a_byte_in_rax", "a_byte_and_zeros_in_rbx"))
    data = described(*sides, {"X": 32}, [], results={"Low": 8})
    for side, place in (("left", "al"), ("right", "bl")):
        data[side] |= {"arguments": {"X": "edi"}, "results": {"Low": place}}
    case, solver = from_mapping(data, ROOT), find_bitwuzla()
    bundle.write(run(case, solver), case, folder)
    # Name the binaries as they are called in this repository, wherever this runs.
    path, sealed = folder / "case.json", json.loads((folder / "manifest.json").read_text())
    path.write_text(path.read_text().replace(f"{ROOT}/", ""))
    sealed["files"]["case.json"] = bundle.digest(path)
    (folder / "manifest.json").write_text(json.dumps(sealed, indent=1) + "\n")
    print(recheck(folder, solver))


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
