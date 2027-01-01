#!/usr/bin/env python3
"""Write down where VEX keeps each register, as the pinned archinfo says.

    python3 tools/registers.py            write src/invexalign/model/registers.py
    python3 tools/registers.py --check    fail if that file is not what archinfo says today

Everything that handles a register takes its place and its width from that file: the
lifter, the machine model, the contracts, the saved evidence and the replays. It is a
file, and not a call to archinfo, because checking a saved proof must not need archinfo.
"""

from __future__ import annotations

import argparse
import itertools
import pathlib
import sys

import archinfo

TARGET = pathlib.Path(__file__).resolve().parents[1] / "src" / "invexalign" / "model" / "registers.py"

ARCHITECTURES = {"x86_64": archinfo.ArchAMD64, "aarch64": archinfo.ArchAArch64}

#: Names that the processor manuals have and archinfo leaves out, or spells in its own way:
#: for each register, the part, its first byte and its size (docs/exceptions.md, X50).
MISSING = {
    "x86_64": {"rsp": {"sp": (0, 2), "spl": (0, 1)}, "rbp": {"bp": (0, 2)}},
    "aarch64": {},
}
#: archinfo's names that no manual has. The high bytes of rbp, rsi and rdi cannot be named in an instruction (X51).
INVENTED = {"x86_64": {"_bp", "bph", "sih", "dih"}, "aarch64": set()}
#: The processor manual's name for a register, where archinfo has another (X51).
RENAMED = {"x86_64": {}, "aarch64": {"xsp": "sp"}}

HEADER = '''"""Where VEX keeps each register. Written by tools/registers.py from {source}, so do not edit it.

For each register: its first byte in VEX's register file, its size in bytes, and its named
parts with their first byte in the register and their size.
"""

Parts = dict[str, tuple[int, int]]

SOURCE = "{source}"

REGISTERS: dict[str, dict[str, tuple[int, int, Parts]]] = {{
'''


class Conflict(ValueError):
    """archinfo and the corrections in this file do not fit together."""


def layout(isa: str) -> dict[str, tuple[int, int, dict[str, tuple[int, int]]]]:
    """Every register of an architecture: its place, its size and its parts."""
    found: dict[str, tuple[int, int, dict[str, tuple[int, int]]]] = {}
    missing, renamed = dict(MISSING[isa]), dict(RENAMED[isa])
    invented = set(INVENTED[isa])
    names: set[str] = set()
    for register in ARCHITECTURES[isa]().register_list:
        name = renamed.pop(register.name, register.name)
        parts = {}
        for part, first, size in register.subregisters:
            if part in invented:
                invented.remove(part)
                continue
            parts[part] = first, size
        for part, place in missing.pop(name, {}).items():
            if part in parts:
                raise Conflict(f"archinfo knows {part} by now, so the correction can go")
            parts[part] = place
        if any(first < 0 or size <= 0 or first + size > register.size for first, size in parts.values()):
            raise Conflict(f"a part of {name} lies outside of it")
        if taken := names & {name, *parts}:
            raise Conflict(f"two registers have the name {min(taken)}")
        names |= {name, *parts}
        found[name] = register.vex_offset, register.size, dict(sorted(parts.items(), key=lambda p: (-p[1][1], p[1][0], p[0])))
    if missing or renamed or invented:
        raise Conflict(f"archinfo has nothing called {', '.join([*missing, *renamed, *invented])}")
    places = sorted((first, first + size, name) for name, (first, size, _) in found.items())
    for (_, end, one), (first, _, other) in itertools.pairwise(places):
        if first < end:
            raise Conflict(f"{one} and {other} overlap")
    return found


def text() -> str:
    """The whole file."""
    lines = [HEADER.format(source=f"archinfo {archinfo.__version__}")]
    for isa in ARCHITECTURES:
        lines.append(f'    "{isa}": {{\n')
        for name, (first, size, parts) in layout(isa).items():
            inner = ", ".join(f'"{part}": ({at}, {width})' for part, (at, width) in parts.items())
            lines.append(f'        "{name}": ({first}, {size}, {{{inner}}}),\n')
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
        print(f"registers: {TARGET.name} is {'up to date' if same else 'not what archinfo says'}")
        return 0 if same else 1
    TARGET.write_text(wanted)
    print(f"registers: wrote {TARGET.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
