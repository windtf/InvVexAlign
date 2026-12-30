"""Run a script of a review as it is, although it reaches for a few things that were different in the pull request it was made for.

There, a function leaves behind the bytes that it changed and one return value. Here it can have several results, each has a name,
and a contract can ask for registers at the end. So the script gets a class for its outputs that has both forms, and the function
that writes a witness gets its old name. The script of the third review makes a small copy of the repository, with a list of the
programs in parity/ that there were. Here there are more, and the copy gets them, too, as they are. One function of candidate.py has
gone, and the script finds it under its old name.
Only the script sees any of this. The modules of the tool keep their own names for everything. Run it in the root of a checkout:

    python3 -BS tests/witness/on_this_version.py tests/witness/check_sibling_replay.py
    python3 -BS tests/witness/on_this_version.py tests/witness/check_saved_evidence.py
"""

import dataclasses
import importlib.util
import json
import os
import pathlib
import runpy
import shutil
import sys
import types
from collections.abc import Callable, Mapping

sys.path.insert(0, str(pathlib.Path.cwd() / "src"))
import invexalign
from invexalign import bundle, traces


@dataclasses.dataclass(frozen=True)
class OneValue:
    """An output as pull request 2 has it, with its value also under the name that it has here."""

    changed: Mapping[int, int]
    value: int
    asked = types.MappingProxyType({})
    stack = None

    @property
    def values(self) -> dict[str, int]:
        return {"return value": self.value}


def with_the_others(source: str | os.PathLike, target: str | os.PathLike, **options: bool) -> str | os.PathLike:
    """Copy a file. With the first program of parity/ come all the programs, tables and case files there."""
    if pathlib.Path(source).name == "candidate.py":
        parity = pathlib.Path(source).parent
        for other in (path for kind in ("*.py", "*.toml", "*.json", "*/*.toml") for path in parity.glob(kind)):
            into = pathlib.Path(target).parent / other.relative_to(parity)
            into.parent.mkdir(exist_ok=True)
            copyfile(other, into)
    return copyfile(source, target, **options)


def with_the_old_name(tests: Callable[[], dict]) -> Callable[[], dict]:
    """Some tests of a script, which write a ledger with a function that candidate.py has no more."""

    def run() -> dict:
        import candidate  # The one of the small copy. It is there only now.

        candidate._text = lambda data: (json.dumps(data, indent=1) + "\n").encode()
        return tests()

    return run


copyfile = shutil.copyfile
shutil.copyfile = with_the_others
invexalign.traces = types.SimpleNamespace(**vars(traces) | {"Output": OneValue})
invexalign.bundle = types.SimpleNamespace(**vars(bundle) | {"_counterexample": getattr(bundle, "_counterexample", None) or bundle._example})
sys.argv = sys.argv[1:]
spec = importlib.util.spec_from_file_location("script", sys.argv[0])
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)
if hasattr(script, "accounting_tests"):
    script.accounting_tests = with_the_old_name(script.accounting_tests)
    sys.exit(script.main())
runpy.run_path(sys.argv[0], run_name="__main__")
