#!/usr/bin/env python3
"""Write down every form of an instruction that some sample contains.

    python3 tools/forms.py            write src/invexalign/forms.py
    python3 tools/forms.py --check    fail if that file is not what the samples contain

The lifter accepts these forms and no others. ``tests/test_instructions.py`` runs all of the
samples, so a form gets on the list only together with a test of what it does.
"""

from __future__ import annotations

import argparse
import collections
import pathlib
import sys

import archinfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "fixtures"), str(ROOT / "src")]

import samples  # noqa: E402

from invexalign import image, instructions  # noqa: E402

TARGET = ROOT / "src" / "invexalign" / "forms.py"
ARCHITECTURES = {"x86_64": archinfo.ArchAMD64, "aarch64": archinfo.ArchAArch64}

HEADER = '''"""The forms of instructions that have been tested. Written by tools/forms.py, so do not edit it.

For each name, the kinds of its operands: ``r32`` for a register, ``m32`` for memory, with the
number of bits, and ``i`` for a constant. On AArch64, an address is spelled out. The opcode is
in brackets, after its prefixes. ``/3`` is the field that completes it, and ``W`` and ``L`` are two
bits of a VEX prefix. On AArch64, it is the highest byte of the instruction.
"""

# fmt: off
FORMS: dict[str, dict[str, tuple[str, ...]]] = {
'''


def found(isa: str) -> dict[str, dict[str, set[str]]]:
    """Each form in the samples of an ISA, by its name and by the rest, with the samples that contain it."""
    library = image.load((ROOT / "fixtures" / "build" / isa / "samples.so").read_bytes())
    # The very decoder that the lifter uses.
    decoder = ARCHITECTURES[isa]().capstone
    forms: dict[str, dict[str, set[str]]] = collections.defaultdict(lambda: collections.defaultdict(set))
    for sample in samples.SAMPLES[isa]:
        if not sample.refused:
            place = library.symbol(sample.name)
            for line in decoder.disasm(library.read(place.address, place.size), place.address):
                forms[line.mnemonic][instructions.form(isa, line)].add(sample.name)
    return forms


def text() -> str:
    """The whole file."""
    lines = [HEADER]
    for isa in ARCHITECTURES:
        lines.append(f'    "{isa}": {{\n')
        for name, forms in sorted(found(isa).items()):
            line = f'        "{name}": ('
            for kinds in sorted(forms):
                if len(line) + len(kinds) > 140:
                    lines.append(f"{line.rstrip()}\n")
                    line = " " * 12
                line += f'"{kinds}", '
            lines.append(f"{line.rstrip()}),\n")
        lines.append("    },\n")
    lines.append("}\n")
    return "".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    wanted = text()
    if options.check:
        same = TARGET.is_file() and TARGET.read_text() == wanted
        print(f"forms: {TARGET.name} is {'up to date' if same else 'not what the samples contain'}")
        return 0 if same else 1
    TARGET.write_text(wanted)
    print(f"forms: wrote {TARGET.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
