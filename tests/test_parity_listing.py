"""P01 to P06: the comparison of our machine code with the authors' archived listings.

Each change is made to a copy, and each test asks for the reason it was made for. A crash or a
failed hash check would not show that the comparison works.
"""

import io
import json
import pathlib
import shutil

import importer
import listing
import manifest
import pytest
import rebuild
from elftools.elf.elffile import ELFFile

from invexalign import decoding, image

PARITY = pathlib.Path(manifest.__file__).parent
BASELINE, GCC = "tsvc-gcc-O1", "tsvc-gcc-O3"


def read(name: str) -> bytes:
    return (PARITY / "binaries" / name).read_bytes()


def body(data: bytes, function: str) -> list[decoding.Instruction]:
    found = image.load(data)
    symbol = found.symbol(function)
    return list(decoding.decode(found.code(symbol), symbol.address))


def listed(name: str, side: str) -> list[str]:
    return list(importer.listings(name)[("left", "right").index(side)])


def patched(name: str, address: int, old: str, new: str) -> bytes:
    """A copy of an image with other bytes at one address."""
    data = bytearray(read(name))
    segment = image.load(bytes(data)).segment(address)
    at = segment.offset + address - segment.address
    before, after = bytes.fromhex(old), bytes.fromhex(new)
    assert data[at : at + len(before)] == before and len(before) == len(after)
    data[at : at + len(after)] = after
    return bytes(data)


def replaced(rows: list[str], old: str, new: str | None, *more: str) -> tuple[list[str], int]:
    """A copy of a listing with its first row ``old`` changed or removed, and where that was."""
    at = rows.index(old)
    return [*rows[:at], *([] if new is None else [new]), *more, *rows[at + 1 :]], at


def test_the_unchanged_sides_agree():
    assert listing.compare("s000", body(read(BASELINE), "s000"), listed("s000-gcc", "left")).agrees
    assert listing.compare("s000", body(read(GCC), "s000"), listed("s000-gcc", "right")).agrees


# ------------------------------------------------------------------------ P01


def test_p01_all_archived_sides_are_our_code():
    """Every byte of every function, at the distance that the added kernel explains, and at no distance at all in the older layout."""
    compared = 0
    for name in importer.pairs():
        case = manifest.contracts.contract(name)
        for program, rows in zip((case.left, case.right), importer.listings(name), strict=True):
            data = read(program.image)
            size = image.load(data).symbol(program.function).size
            found = listing.compare(program.function, body(data, program.function), rows, manifest.moved(program.image)[program.function])
            assert found.divergence is None and found.size == size, f"{name}: {found.divergence}"
            older = (PARITY / "provenance" / "archived-layout" / program.image).read_bytes()
            found = listing.compare(program.function, body(older, program.function), rows, 0)
            assert found.divergence is None and found.size == size, f"{name}, archived layout: {found.divergence}"
            compared += 1
    assert compared == 112


# ------------------------------------------------------------------------ P02


def test_p02_a_constant_with_the_same_low_byte_is_another_constant():
    rows, at = replaced(listed("s000-gcc", "left"), "movl $0x0, %eax", "movl $0x100, %eax")
    ours = body(read(BASELINE), "s000")
    found = listing.compare("s000", ours, rows).divergence
    assert found.kind == "constant"
    assert found.encoding.hex() == "b800000000" and found.address == next(i.address for i in ours if i.encoding.hex() == "b800000000")
    assert "0x0" in found.ours and "0x100" in found.theirs
    assert at == 6  # the first of the two moves, before the loop


# ------------------------------------------------------------------------ P03


def test_p03_a_missing_return_is_noticed():
    rows = listed("s000-gcc", "left")
    assert rows[-1] == "retq"
    ours = body(read(BASELINE), "s000")
    found = listing.compare("s000", ours, rows[:-1]).divergence
    assert (found.kind, found.address, found.encoding) == ("end of the listing", ours[-1].address, b"\xc3")


def test_p03_an_extra_instruction_in_the_listing_is_noticed():
    found = listing.compare("s000", body(read(BASELINE), "s000"), [*listed("s000-gcc", "left"), "xorl %eax, %eax"]).divergence
    assert found.kind == "end of the function" and found.theirs == "xorl %eax, %eax"


def with_size(name: str, function: str, size: int) -> bytes:
    """A copy of an image whose symbol table gives a function another size."""
    data = bytearray(read(name))
    file = ELFFile(io.BytesIO(data))
    table = file.get_section_by_name(".symtab")
    (index,) = (n for n, symbol in enumerate(table.iter_symbols()) if symbol.name == function)
    at = table["sh_offset"] + index * table["sh_entsize"] + 16
    data[at : at + 8] = size.to_bytes(8, "little")
    return bytes(data)


def test_p03_an_extra_instruction_inside_the_symbol_is_noticed():
    """In this image the next function follows at once, so a longer symbol takes in its first instruction."""
    symbol = image.load(read(BASELINE)).symbol("s000")
    following = next(decoding.decode(image.load(read(BASELINE)).read(symbol.address + symbol.size, 15), symbol.address + symbol.size))
    assert not following.padding
    ours = body(with_size(BASELINE, "s000", symbol.size + len(following.encoding)), "s000")
    found = listing.compare("s000", ours, listed("s000-gcc", "left")).divergence
    assert (found.kind, found.address, found.encoding) == ("end of the listing", following.address, following.encoding)


def test_p03_a_symbol_that_ends_inside_an_instruction_is_refused():
    symbol = image.load(read(BASELINE)).symbol("s000")
    with pytest.raises(image.ImageError, match="no instruction starts with"):
        body(with_size(BASELINE, "s000", symbol.size + 1), "s000")


# ------------------------------------------------------------------------ P04


@pytest.fixture
def copy(tmp_path, monkeypatch):
    """The import in a folder of its own, for a manifest that is written from changed files."""
    folder = tmp_path / "parity"
    unused = {str(PARITY): {"__pycache__", "attempts", "baseline", "reviewed"}}
    shutil.copytree(PARITY, folder, ignore=lambda place, names: unused.get(str(place), set()) & set(names))
    for module, name in ((manifest, "HERE"), (importer, "HERE"), (rebuild, "HERE")):
        monkeypatch.setattr(module, name, folder)
    monkeypatch.setattr(manifest, "INPUTS", folder / "checker" / "inputs")
    caches = (manifest.program, manifest.body, manifest.moved, manifest.their_constants)
    for cache in caches:
        cache.cache_clear()
    yield folder
    for cache in caches:
        cache.cache_clear()


def test_p04_changed_code_is_noticed_whatever_the_saved_text_and_hash_say(copy):
    """The saved disassembly still shows the old constant, and the manifest is written anew with the new hash."""
    address = next(i.address for i in body(read(BASELINE), "s000") if i.encoding.hex() == "b800000000")
    changed = patched(BASELINE, address, "b800000000", "b800010000")
    (copy / "binaries" / BASELINE).write_bytes(changed)
    data = manifest.manifest()
    assert data["images"][BASELINE]["sha256"] == image.load(changed).sha256
    assert (copy / "binaries" / f"{BASELINE}.dis").read_text() == (PARITY / "binaries" / f"{BASELINE}.dis").read_text()
    expected = f"constant at {address:#x}: b8 00 01 00 00 is $0x100 (32 bits), the listing has 0x0"
    found = [problem for problem in manifest.problems(data) if problem.startswith("s000-gcc: the left side is not the archived listing:")]
    assert len(found) == 1 and expected in found[0]


# ------------------------------------------------------------------------ P05


@pytest.mark.parametrize(
    "change, old, new, kind",
    [
        ("branch destination", "77e2", "77e3", "branch target"),
        ("register", "31d2", "31c9", "register"),
        ("base register", "0f298070106000", "0f298170106000", "base register"),
        ("scale", "8d04fd00000000", "8d04bd00000000", "scale"),
        ("displacement", "660f6f8080126000", "660f6f8084126000", "displacement"),
        ("operand width", "4883c010", "4083c010", "width"),
        ("address of a constant", "660f6f0dbae9ffff", "660f6f0dcae9ffff", "relative address"),
    ],
)
def test_p05_every_part_of_an_instruction_counts(change, old, new, kind):
    ours = body(read(GCC), "s000")
    (address,) = (i.address for i in ours if i.encoding.hex() == old)
    found = listing.compare("s000", body(patched(GCC, address, old, new), "s000"), listed("s000-gcc", "right"), manifest.moved(GCC)["s000"]).divergence
    assert (found.kind, found.address, found.encoding.hex()) == (kind, address, new), change


def test_p05_the_bytes_of_a_constant_count(copy):
    """The instruction is the same, but the value it loads is not the one that the authors' checker is told."""
    (copy / "binaries" / GCC).write_bytes(patched(GCC, 0x601A80, "01000000", "02000000"))
    found = manifest.problems(manifest.manifest())
    assert "s000-gcc: the authors' checker is told other bytes at 0x601a80" in found
    assert not any("listing" in problem for problem in found)


# ------------------------------------------------------------------------ P06


def example(text: str) -> tuple[str, str]:
    """A pair and a side whose listing has this row."""
    return next((name, side) for name in importer.pairs() for side in ("left", "right") if text in listed(name, side))


def compare(name: str, side: str, rows: list[str], distance: int | None = None) -> listing.Comparison:
    program = getattr(manifest.contracts.contract(name), side)
    return listing.compare(program.function, body(read(program.image), program.function), rows, distance)


@pytest.mark.parametrize("other", ["$0xfc", "$0xfffffffb", "$0x4", "$0x1fffffffc"])
def test_p06_a_negative_constant_is_accepted_only_in_its_own_spelling(other):
    """``48 83 c2 fc`` adds -4. The archive shows the 32-bit field that extends to it."""
    row = "addq $0xfffffffc, %rdx"
    name, side = example(row)
    rows = listed(name, side)
    accepted = compare(name, side, rows)
    assert accepted.agrees and accepted.spellings["signed constant"]
    rejected = compare(name, side, replaced(rows, row, f"addq {other}, %rdx")[0]).divergence
    assert rejected.kind == "constant" and rejected.encoding.hex() == "4883c2fc"


def test_p06_padding_is_accepted_only_with_all_its_bytes():
    name, side = "vpv-gcc", "right"
    rows = listed(name, side)
    at = rows.index("nop")
    assert compare(name, side, rows).spellings["padding"]
    for changed in ([*rows[:at], *rows[at + 1 :]], [*rows[:at], "nop", *rows[at:]]):
        assert compare(name, side, changed).divergence.kind == "padding"
    found = compare(name, side, [*rows[:at], "xorl %eax, %eax", *rows[at + 1 :]]).divergence
    assert found.kind == "padding"


def moved(rows: list[str], by: int, also_relative: bool) -> list[str]:
    """The same code somewhere else: every label moves along, and distances to the data change."""

    def label(match) -> str:
        return f".L_{int(match[1], 16) + by:x}"

    def relative(match) -> str:
        there = int(match[1], 16) - by
        return f"{'-' if there < 0 else ''}{abs(there):#x}(%rip)"

    found = [manifest.re.sub(r"\.L_([0-9a-f]+)", label, row) for row in rows]
    return [manifest.re.sub(r"(-?0x[0-9a-f]+)\(%rip\)", relative, row) for row in found] if also_relative else found


def test_p06_moved_code_is_accepted_only_if_everything_it_refers_to_stays():
    rows = listed("s000-gcc", "right")
    assert compare("s000-gcc", "right", moved(rows, 0x4000, True)).distance == 0x1000 - 0x4000
    assert compare("s000-gcc", "right", moved(rows, 0x4000, True)).agrees
    found = compare("s000-gcc", "right", moved(rows, 0x4000, False)).divergence
    assert found.kind == "relative address" and "0x601a80" in found.ours
    one_label = [row.replace(".L_6020ee", ".L_6020ef") for row in rows]
    assert compare("s000-gcc", "right", one_label).divergence.kind in ("label", "branch target")


# ------------------------------------------------------------------ the parser


@pytest.mark.parametrize(
    "row",
    ["movl $0x0 %eax", "movl %eax, %zax", "movl 0x4(%eax), %eax", "frob %eax", "movl $-0x4, %eax", "movl 0x4(%rax,%rcx,3), %eax", "movl (), %eax", "jne 0x40"],
)
def test_a_row_outside_the_notation_is_refused(row):
    with pytest.raises(listing.Unreadable):
        listing.read_row(row)


def test_the_image_reader_refuses_what_it_cannot_vouch_for():
    data = read(BASELINE)
    for broken in (b"", b"\x7fELF", data[: len(data) // 2], b"\x7fELF\x01" + data[5:]):
        with pytest.raises(image.ImageError):
            image.load(broken)
    found = image.load(data)
    with pytest.raises(image.ImageError, match="no functions are called"):
        found.symbol("nothing")
    with pytest.raises(image.ImageError, match="no segment holds"):
        found.read(0x700000, 4)


def test_the_manifest_names_what_it_found():
    cases = json.loads(manifest.MANIFEST.read_text())["cases"]
    side = cases["s000-gcc"]["right"]
    assert side["constants"] == [{"address": "0x601a80", "bytes": "01000000" * 4, "in the authors' file": "the same"}]
    assert side["archived run"]["spellings"] == {"relative address": 1}
    assert cases["paper_example"]["left"]["authors' image"]["same code"] is False
    assert cases["aplas17"]["right"]["authors' image"]["same code"] is True
