#!/usr/bin/env python3
"""One record for each of the 59 comparisons, in manifest.json.

    python3 parity/manifest.py            write it from sources/, archive/, binaries/ and contracts.toml
    python3 parity/manifest.py --check    validate the committed files against it

A record says which bytes are compared, where they come from, how they relate to what the
authors ran, which theorem is claimed about them, and what the paper reports. All facts about
the programs come from the ELF files themselves, decoded anew each time. The listings in
binaries/*.dis are written from the same bytes, for people to read. Nothing reads them back.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import pathlib
import re
import sys
from collections import Counter
from collections.abc import Sequence

import capstone
import contracts
import importer
import listing
import rebuild

from invexalign import decoding, image
from invexalign.instructions import form

HERE = pathlib.Path(__file__).resolve().parent
MANIFEST = HERE / "manifest.json"
INPUTS = HERE / "checker" / "inputs"
SEED = importer.SEED
PAPER = json.loads((HERE / "paper.json").read_text())

#: How sure we are that an image holds the code that the authors ran.
VALIDATED = "historically validated rebuild"
RECIPE = "recipe-only rebuild"
#: The archived TSVC images had no ``s115``, and their code began one page lower. See rebuild.py.
LATER_KERNEL, CODE_MOVED = "s115", 0x1000
#: Instructions that use a vector register for a single number. ``pxor`` and ``xorps`` of a register with itself only make it zero.
SINGLE = frozenset(("addss", "cvtsi2ss", "cvttss2si", "movd", "mulss"))


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@functools.cache
def program(path: str) -> image.Image:
    """An image in one of the folders with binaries."""
    return image.load((HERE / path).read_bytes())


@functools.cache
def body(path: str, function: str) -> tuple[decoding.Instruction, ...]:
    """All instructions of a function. Together they cover each of its bytes once."""
    found = program(path)
    symbol = found.symbol(function)
    return tuple(decoding.decode(found.code(symbol), symbol.address))


# ------------------------------------------------------- where the code comes from


@functools.cache
def moved(name: str) -> dict[str, int]:
    """How far each function lies above its place in the authors' log, by our explanation of the move.

    The code of the TSVC images began one page lower, and everything after ``s115`` was closer by
    the room that it takes. The log of strlen shows an object file, where ``func_2`` lies at 0.
    """
    functions = [s for s in program(f"binaries/{name}").symbols if s.kind == "function"]
    if name == "strlen-gcc-O1":
        first = program(f"binaries/{name}").symbol("func_2").address
        return {s.name: first for s in functions}
    later = next(s for s in functions if s.name == LATER_KERNEL)
    following = min(s.address for s in functions if s.address > later.address)
    return {s.name: CODE_MOVED + (following - later.address if s.address > later.address else 0) for s in functions}


def _agreement(found: listing.Comparison, size: int) -> dict:
    """A comparison as a record. ``problem`` is there only if the two sides are not the same code."""
    whole = found.agrees and found.size == size
    problem = {} if whole else {"problem": str(found.divergence or f"{found.size} of {size} bytes compared")}
    return {"instructions": found.instructions, "bytes": found.size, "spellings": dict(sorted(found.spellings.items())), **problem}


def _archived(path: str, function: str, name: str, side: int) -> dict:
    """Our function against the listing in the authors' log of the same comparison."""
    code, size = body(path, function), program(path).symbol(function).size
    listed = importer.listings(name)[side]
    known = path.removeprefix("binaries/")
    distance = moved(known)[function]
    found = listing.compare(function, code, listed, distance)
    record = {"listing": f"archive/{name}.lst", "moved by": hex(distance), "padding after": found.padding_after, **_agreement(found, size)}
    if known in rebuild.TSVC:
        same_place = f"provenance/archived-layout/{known}"
        there = listing.compare(function, body(same_place, function), listed, 0)
        record["in the archived layout"] = {
            "image": same_place,
            "moved by": "0x0",
            **{key: value for key, value in _agreement(there, program(same_place).symbol(function).size).items() if key in ("bytes", "problem")},
        }
    return record


def _authors_image(name: str, function: str) -> dict:
    """What the authors' makefile gives for the same function in their image, which has a later compiler."""
    ours, theirs = f"binaries/{name}", f"provenance/authors-image/{name}"
    difference = listing.first_difference(body(ours, function), body(theirs, function))
    symbol = program(theirs).symbol(function)
    record = {"image": theirs, "address": hex(symbol.address), "size": symbol.size, "same code": difference is None}
    return record | ({"first difference": str(difference)} if difference else {})


def _reference_input(name: str, role: str, path: str, function: str) -> dict:
    """The file that the authors' checker reads for this function."""
    folder = {"tsvc": "TSVC"}.get(contracts.family(name), name)
    file = INPUTS / folder / contracts.reference_files(name)[role]
    found = listing.compare_extracted(function, body(path, function), file.read_text())
    size = program(path).symbol(function).size
    return {"file": str(file.relative_to(HERE)), "sha256": _sha256(file.read_bytes()), "padding after": found.padding_after, **_agreement(found, size)}


@functools.cache
def their_constants() -> dict[int, int]:
    """The read-only bytes that the authors give their checker, by address."""
    with open(HERE / "sources" / "TSVC" / "rodata") as text:
        (test,) = importer.read_tests(text, ())
    return {int(first, 16) + n: byte for first, data in test["memory"].items() for n, byte in enumerate(bytes.fromhex(data))}


def _constants(name: str, path: str, function: str) -> list[dict]:
    """Every read-only value that the function names by its address, next to what the authors' checker is told."""
    found = {}
    told = contracts.contract(name).rodata is not None
    for instruction in body(path, function):
        for operand in instruction.operands:
            if isinstance(operand, decoding.Memory) and operand.relative and operand.size:
                if "w" in program(path).segment(operand.offset, operand.size).permissions:
                    continue
                value = program(path).read(operand.offset, operand.size)
                theirs = bytes(their_constants()[operand.offset + n] for n in range(operand.size)) if told else None
                found[operand.offset] = {
                    "address": hex(operand.offset),
                    "bytes": value.hex(),
                    "in the authors' file": {None: "not given to their checker", value: "the same"}.get(theirs, "different"),
                }
    return [found[address] for address in sorted(found)]


@functools.cache
def _decoder() -> capstone.Cs:
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    return decoder


def _vectors(code: Sequence[decoding.Instruction]) -> dict:
    """The instructions that use a vector register, by the form that the lifter knows them under, and how many of them do several numbers at once."""
    forms: Counter[str] = Counter()
    several = 0
    for instruction in code:
        if any(isinstance(o, decoding.Register) and o.name.startswith("xmm") for o in instruction.operands):
            (found,) = _decoder().disasm(instruction.encoding, instruction.address)
            forms[f"{found.mnemonic} {form('x86_64', found)}"] += 1
            zeroes = found.mnemonic in ("pxor", "xorps") and instruction.operands[0] == instruction.operands[1]
            several += found.mnemonic not in SINGLE and not zeroes
    return {"vector instructions": dict(sorted(forms.items())), "on several numbers at once": several}


def _side(name: str, role: str) -> dict:
    case = contracts.contract(name)
    side = case.left if role == "target" else case.right
    path = f"binaries/{side.image}"
    symbol = program(path).symbol(side.function)
    code = body(path, side.function)
    inside = [r for r in program(path).relocations if symbol.address <= r.address < symbol.address + symbol.size]
    if inside:
        raise image.ImageError(f"{side.function} in {side.image} has bytes that the loader fills in")
    record = {
        "image": side.image,
        "function": side.function,
        "address": hex(symbol.address),
        "size": symbol.size,
        "code sha256": _sha256(program(path).code(symbol)),
        "instructions": len(code),
        **_vectors(code),
    }
    if (HERE / "archive" / f"{name}.lst").exists():
        record["archived run"] = _archived(path, side.function, name, 0 if role == "target" else 1)
    if side.image in rebuild.THEIRS:
        record["authors' image"] = _authors_image(side.image, side.function)
    record["reference input"] = _reference_input(name, role, path, side.function)
    if constants := _constants(name, path, side.function):
        record["constants"] = constants
    return record


# -------------------------------------------------------------------- the records


def _image(name: str) -> dict:
    """Everything about an image that does not depend on a comparison."""
    compiler, flags, source, link = rebuild.RECIPES[name]
    found = program(f"binaries/{name}")
    script = link.partition(" -T ")[2]
    recipe = {"compiler": compiler, "flags": flags, "source": f"sources/{source}", "source sha256": rebuild.sha256(HERE / "sources" / source), "link": link}
    if script:
        recipe["linker script sha256"] = rebuild.sha256(HERE / "sources" / script)
    recipe["compiled in"] = rebuild.TOOLCHAIN["gcc" if compiler == rebuild.GCC else "clang"]["image"]
    recipe["linked in"] = rebuild.TOOLCHAIN["clang"]["image"]
    return {
        "sha256": found.sha256,
        "format": f"64-bit little-endian ELF, {found.kind}",
        "isa": found.isa,
        "abi": "sysv",
        "entry": hex(found.entry),
        "provenance": VALIDATED if name in rebuild.TSVC or name == "strlen-gcc-O1" else RECIPE,
        "recipe": recipe,
        "segments": [
            {"address": hex(s.address), "size": s.size, "bytes in the file": len(s.contents), "permissions": s.permissions, "sha256": _sha256(s.contents)}
            for s in found.segments
        ],
        "variables": {s.name: [hex(s.address), s.size] for s in found.symbols if s.kind == "object"},
        "relocations": [[hex(r.address), r.kind, r.symbol, r.addend] for r in found.relocations],
        "disassembly": f"binaries/{name}.dis",
    }


def _paper(name: str) -> dict:
    if name in PAPER["examples"]:
        return {"outcome": "proved", "note": PAPER["examples"][name]}
    kernel, target = name.split("-")
    row = PAPER["rows"][kernel]
    lines, outcome, marks = row[1:4] if target == "gcc" else row[4:7]
    found = {"outcome": outcome, "vectorized": "NV" not in marks, "lines": [row[0], lines]}
    if "S" in marks:
        found["stack assumptions"] = True
    if name in PAPER["notes"]:
        found["note"] = PAPER["notes"][name]
    return found


def cases() -> dict[str, dict]:
    runs = json.loads((HERE / "archive" / "index.json").read_text())["runs"] | json.loads((HERE / "archive" / "examples.json").read_text())
    found = {}
    for name in contracts.names():
        case = contracts.contract(name)
        found[name] = {
            "gates": (["B"] if name in SEED["examples"] or name in SEED["public"] else []) + ["C"],
            "required": name not in SEED["paper_timeout"],
            "expected": "EQUIVALENT",
            "contract": {"version": case.version, "sha256": case.digest},
            "left": _side(name, "target"),
            "right": _side(name, "rewrite"),
            "reference": {"files": contracts.reference_files(name), "settings": contracts.search(name).effective()},
            "paper": _paper(name),
        }
        if name in runs:
            found[name]["archived run"] = runs[name]
    return found


def manifest() -> dict:
    return {
        "schema": 2,
        "reference": {"repository": importer.REPOSITORY, "revision": importer.REVISION},
        "images": {name: _image(name) for name in rebuild.RECIPES},
        "cases": cases(),
    }


def problems(data: dict) -> list[str]:
    """What is wrong with a manifest, given the seed list from the brief."""
    if list(data["cases"]) != [*SEED["examples"], *importer.pairs()]:
        return ["the cases are not the 59 from benchmarks.json, in that order"]
    found = []
    for name, case in data["cases"].items():
        for side in ("left", "right"):
            record = case[side]
            archived = record.get("archived run", {})
            for what, entry in (
                ("the archived listing", archived),
                ("the archived listing at its own address", archived.get("in the archived layout", {})),
                ("the file that the authors' checker reads", record["reference input"]),
            ):
                if "problem" in entry:
                    found.append(f"{name}: the {side} side is not {what}: {entry['problem']}")
            for constant in record.get("constants", []):
                if constant["in the authors' file"] == "different":
                    found.append(f"{name}: the authors' checker is told other bytes at {constant['address']}")
            if data["images"][record["image"]]["provenance"] == VALIDATED and not archived:
                found.append(f"{name}: no archived run validates the {side} side")
        if "archived run" in case and (case["archived run"]["outcome"] == "Equivalent: yes") != (case["paper"]["outcome"] == "proved"):
            found.append(f"{name}: the archived run and the paper disagree")
        vectorized = case["right"]["on several numbers at once"] > 0
        if case["paper"].get("vectorized", vectorized) != vectorized and name not in PAPER["notes"]:
            found.append(f"{name}: the paper says {'' if not vectorized else 'not '}vectorized, the code says otherwise")
        for array in contracts.contract(name).arrays:
            for side in ("left", "right"):
                known = data["images"][case[side]["image"]]["variables"].get(array.name)
                if known != [hex(array.address), array.count * array.stride]:
                    found.append(f"{name}: the contract has {array.name} at {array.address:#x}, the {side} image has {known}")
    return found


def render(data: dict) -> str:
    """JSON with short lists on one line."""
    text = json.dumps(data, indent=1)
    return re.sub(r"\[\s+([^\[\]{}]*?)\s+\]", lambda m: f"[{re.sub(r',\s+', ', ', m[1])}]", text) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="change nothing, fail if a file is out of date")
    check = parser.parse_args().check
    data = manifest()
    bad = problems(data)
    files = {HERE / entry["disassembly"]: decoding.disassembly(program(f"binaries/{name}")) for name, entry in data["images"].items()}
    files[MANIFEST] = render(data)
    assert json.loads(files[MANIFEST]) == data
    for path, text in files.items():
        if not check:
            path.write_text(text)
        elif not path.exists() or path.read_text() != text:
            bad.append(f"{path.relative_to(HERE)} is out of date")
    sides = [case[side] for case in data["cases"].values() for side in ("left", "right")]
    for problem in bad:
        print(f"manifest: {problem}")
    print(
        f"manifest: {len(data['cases'])} cases, {sum('archived run' in side for side in sides)} sides compared with archived listings, "
        f"{sum('reference input' in side for side in sides)} with the reference's inputs, {len(bad)} problems"
    )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
