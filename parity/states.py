#!/usr/bin/env python3
"""The authors' own test inputs, in the form that a case file can name.

    python3 parity/states.py [--from CHECKOUT]            write states/
    python3 parity/states.py [--from CHECKOUT] --check    compare instead, and change nothing

The tests for TSVC are part of checker/inputs. Those of the two examples are only in the
authors' repository, so without a checkout of it they are left alone.

Their files list whole machine states: registers, and the bytes of memory that are valid.
We keep the registers that the contract makes equal on both sides and all of memory but
the stack, which every run here gets for itself. The files are large, so states/ has an
even selection from each. How many there were, and which ones we took, is written down
with them.

Three things about the files are worth knowing:

* The tests for the TSVC kernels give two values for every byte of the second array: once
  as part of that array and once as the end of the first one, which is listed at twice its
  size. We take the array's own.
* 47 of the 52 tests of paper_example start at an address that the authors' own assumption
  for that comparison rules out. The other five have at most seven words, and all of them are
  zero. So there is no file for them here.
* Tests are only a source of ideas. No proof depends on them.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import pathlib
import re
import sys
from collections.abc import Iterator

import contracts

HERE = pathlib.Path(__file__).resolve().parent
STATES = HERE / "states"

#: The authors' file for each family of comparisons, and how many of its tests to keep.
FILES = {"tsvc": ("pldi19/TSVC/testcases/256", 128), "strlen": ("pldi19/strlen/testcases.good", 192), "aplas17": ("pldi19/aplas17/testcases.good", 96)}
#: The files that we have a copy of.
OURS = {"tsvc": HERE / "checker" / "inputs" / "TSVC" / "testcases" / "256.xz"}

_TEST = re.compile(r"^Testcase (\d+):$", re.MULTILINE)
_REGISTER = re.compile(r"^%(r\w+)\s+((?:[0-9a-f]{2} ?){8})\s*$", re.MULTILINE)
#: The bounds of a segment, highest address first.
_SEGMENT = re.compile(r"^\[ (\w{8}) (\w{8}) - (\w{8}) (\w{8}) \]$", re.MULTILINE)
#: Eight bytes, highest address first: which of them are valid, and what they hold.
_ROW = re.compile(r"^(\w{8}) (\w{8})   ((?:[v.] ){8})  ((?:[0-9a-f]{2} ){8})", re.MULTILINE)


def tests(text: str) -> Iterator[tuple[int, dict[str, int], list[tuple[range, dict[int, int]]]]]:
    """The tests of one of their files: place in the file, registers and segments of memory.

    Their own numbers start again with every part that a file was put together from, so they are no names.
    """
    _, *parts = _TEST.split(text)
    for number, body in enumerate(parts[1::2]):
        registers = {name: int(value.replace(" ", ""), 16) for name, value in _REGISTER.findall(body)}
        _, *pieces = _SEGMENT.split(body)
        segments = []
        for a, b, c, d, rows in zip(*(pieces[i::5] for i in range(5)), strict=True):
            cells = {}
            for high, low, valid, held in _ROW.findall(rows):
                for place, (ok, value) in enumerate(zip(valid.split(), held.split(), strict=True)):
                    if ok == "v":
                        cells[int(high + low, 16) + 7 - place] = int(value, 16)
            segments.append((range(int(c + d, 16), int(a + b, 16)), cells))
        yield number, registers, segments


def state(family: str, number: int, registers: dict[str, int], segments: list[tuple[range, dict[int, int]]]) -> dict:
    contract = contracts.contract(next(name for name in contracts.names() if contracts.family(name) == family))
    inputs = {register.capitalize(): hex(registers[register]) for register in contracts.inputs(contract)}
    memory: dict[int, int] = {}
    stack = registers["rsp"] - 1
    # A segment comes with the array at its start, so the one that starts last has the array's own bytes.
    for place, cells in sorted(segments, key=lambda s: s[0].start):
        if stack not in place:
            memory |= cells
    return {"name": f"test-{number}", "inputs": inputs, "memory": {hex(first): held.hex() for first, held in stretches(memory)}}


def stretches(cells: dict[int, int]) -> Iterator[tuple[int, bytes]]:
    """Neighbouring bytes joined together."""
    addresses = sorted(cells)
    first = 0
    for i in range(1, len(addresses) + 1):
        if i == len(addresses) or addresses[i] != addresses[i - 1] + 1:
            yield addresses[first], bytes(cells[a] for a in addresses[first:i])
            first = i


def selection(family: str, checkout: pathlib.Path | None) -> str | None:
    path, wanted = FILES[family]
    if family in OURS:
        data = lzma.decompress(OURS[family].read_bytes())
    elif checkout:
        data = (checkout / path).read_bytes()
    else:
        return None
    found = list(tests(data.decode()))
    chosen = [found[i * len(found) // wanted] for i in range(wanted)] if len(found) > wanted else found
    record = {"schema": 1, "from": {"file": path, "sha256": hashlib.sha256(data).hexdigest(), "tests": len(found)}}
    return json.dumps({**record, "states": [state(family, *test) for test in chosen]}, indent=1) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--from", dest="checkout", type=pathlib.Path, metavar="CHECKOUT", help="a checkout of the authors' repository")
    parser.add_argument("--check", action="store_true", help="change nothing, fail if a file would change")
    options = parser.parse_args()
    changed = 0
    for family in FILES:
        text, path = selection(family, options.checkout), STATES / f"{family}.json"
        if text is None:
            continue
        same = path.exists() and path.read_text() == text
        changed += not same
        print(f"states: {path.name} has {len(json.loads(text)['states'])} states, {'as before' if same else 'which differ' if options.check else 'written'}")
        if not options.check:
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
    return 1 if options.check and changed else 0


if __name__ == "__main__":
    sys.exit(main())
