"""Run a script of a review as it is, although it reaches for two things inside the tool that pull request 2 has and this version has not.

There, a function leaves behind the bytes that it changed and one return value. Here it can have several results, and each has
a name. So the script gets a class for its outputs that has both forms, and the function that writes a witness gets its old name.
Only the script sees them. The modules of the tool keep their own names for everything. Run it in the root of a checkout:

    python3 -BS tests/witness/on_this_version.py tests/witness/check_sibling_replay.py
"""

import dataclasses
import pathlib
import runpy
import sys
import types
from collections.abc import Mapping

sys.path.insert(0, str(pathlib.Path.cwd() / "src"))
import invexalign
from invexalign import bundle, traces


@dataclasses.dataclass(frozen=True)
class OneValue:
    """An output as pull request 2 has it, with its value also under the name that it has here."""

    changed: Mapping[int, int]
    value: int

    @property
    def values(self) -> dict[str, int]:
        return {"return value": self.value}


invexalign.traces = types.SimpleNamespace(**vars(traces) | {"Output": OneValue})
invexalign.bundle = types.SimpleNamespace(**vars(bundle) | {"_counterexample": getattr(bundle, "_counterexample", None) or bundle._example})
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
