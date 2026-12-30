"""What happens when a library fails: its failure is reported, and no older code of ours takes over.

Each test breaks one library where the product calls it, and then uses the product as anyone would,
through the command line or through the manifest of the benchmarks.
"""

import copy
import importlib.metadata
import itertools
import json
import pathlib
import re
import sys
import tomllib

import archinfo
import capstone
import networkx
import pytest
import pyvex
from angr.engines.vex.claripy import irop
from elftools.common.exceptions import ELFError
from elftools.elf.elffile import ELFFile

from invexalign import decoding, engines, image
from invexalign import registers as layouts
from invexalign.cli import main
from invexalign.isa import SYSV

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "parity"), str(ROOT / "tools")]

import manifest  # noqa: E402
import registers  # noqa: E402


@pytest.fixture
def verify(tmp_path, capsys, bitwuzla):
    """``aligncheck verify`` on a small case: its status, everything it said, and the saved result."""

    def run(case="minimal", *more):
        status = main(["verify", str(ROOT / "cases" / f"{case}.toml"), "--out", str(tmp_path / "out"), *more])
        result = tmp_path / "out" / "result.json"
        said = capsys.readouterr()
        return status, said.out + said.err, json.loads(result.read_text()) if result.exists() else {}

    return run


@pytest.fixture
def fresh_manifest():
    """The manifest without anything that an earlier test may have worked out."""
    kept = [f for f in vars(manifest).values() if hasattr(f, "cache_clear")]
    for function in kept:
        function.cache_clear()
    yield manifest.manifest
    for function in kept:
        function.cache_clear()


def test_the_small_case_is_fine_as_it_is(verify):
    assert verify()[0] == 0


# ------------------------------------------------------------------ ELF files


def broken(*_, **__):
    raise ELFError("injected")


def test_without_an_elf_reader_there_is_no_manifest(fresh_manifest, monkeypatch):
    monkeypatch.setattr(ELFFile, "iter_segments", broken)
    with pytest.raises(image.ImageError, match="injected"):
        fresh_manifest()


def test_without_an_elf_reader_nothing_is_replayed(verify, monkeypatch):
    # The lifter reads files with CLE, so here only our own use of the library fails.
    monkeypatch.setattr(image, "ELFFile", broken)
    status, _, result = verify("wrong-mask")
    assert status == 2 and result["verdict"] == "UNKNOWN"
    assert "cannot load" in json.dumps(result) and "injected" in json.dumps(result)


def test_an_elf_reader_that_forgets_a_segment_is_noticed(verify, monkeypatch):
    whole = ELFFile.iter_segments
    monkeypatch.setattr(image.ELFFile, "iter_segments", lambda self, *kind: itertools.islice(whole(self, *kind), 1))
    status, _, result = verify("wrong-mask")
    assert status == 2, result["reason"]


# ------------------------------------------------------------------- decoding


class Shorter:
    """A decoder that stops one instruction before the end."""

    def __init__(self, real):
        self.real = real

    def __getattr__(self, name):
        return getattr(self.real, name)

    def disasm(self, *arguments, **named):
        return iter(list(self.real.disasm(*arguments, **named))[:-1])


def test_a_decoder_that_drops_an_instruction_spoils_the_manifest(fresh_manifest, monkeypatch):
    whole = capstone.Cs.disasm
    monkeypatch.setattr(capstone.Cs, "disasm", lambda self, *a, **k: iter(list(whole(self, *a, **k))[:-1]))
    with pytest.raises(image.ImageError):
        fresh_manifest()


def test_a_decoder_that_drops_an_instruction_stops_the_verifier(verify, monkeypatch):
    real = archinfo.ArchAMD64.capstone.fget
    monkeypatch.setattr(archinfo.ArchAMD64, "capstone", property(lambda self: Shorter(real(self))))
    status, said, _ = verify()
    assert status == 2 and "undecodable" in said


def test_a_decoder_that_names_another_instruction_does_not_agree_with_vex(verify, monkeypatch):
    """Capstone says what an instruction reads and writes, and VEX has to do just that."""
    real = capstone.CsInsn.regs_access
    monkeypatch.setattr(capstone.CsInsn, "regs_access", lambda self: ([], []) if self.mnemonic == "xor" else real(self))
    status, said, _ = verify()
    assert status == 2, said


# ------------------------------------------------------------ registers and VEX


def test_the_register_table_is_what_archinfo_says():
    assert registers.TARGET.read_text() == registers.text()
    assert f"archinfo {importlib.metadata.version('archinfo')}" == layouts.SOURCE
    # The names that people use have the widths that the processor manuals give them.
    assert [layouts.REGISTERS["x86_64"]["rax"][2][part] for part in ("eax", "ax", "al", "ah")] == [(0, 4), (0, 2), (0, 1), (1, 1)]
    assert [SYSV.view(name) for name in ("esi", "sil", "xmm3")] == [("rsi", 32), ("rsi", 8), ("ymm3", 128)]


def gone(register):
    return []


def moved(register):
    register.vex_offset += 4
    return [register]


def other_part(register):
    register.subregisters = [("esi", 0, 2), *register.subregisters[1:]]
    return [register]


def part_outside(register):
    register.subregisters = [("esi", 6, 4), *register.subregisters[1:]]
    return [register]


@pytest.mark.parametrize("change", [gone, moved, other_part, part_outside])
def test_other_metadata_makes_another_table_or_none(change, monkeypatch):
    """A register that is gone, that lies over another one, or that has other parts: a check of the table notices each."""
    real = archinfo.ArchAMD64.__init__

    def changed(self, *arguments, **named):
        real(self, *arguments, **named)
        self.register_list = [new for old in self.register_list for new in (change(copy.copy(old)) if old.name == "rsi" else [old])]

    monkeypatch.setattr(archinfo.ArchAMD64, "__init__", changed)
    if change is other_part:
        assert registers.text() != registers.TARGET.read_text()
    else:
        with pytest.raises(registers.Conflict, match=r"rsi|sih"):
            registers.text()


def test_metadata_that_moved_a_register_stops_the_verifier(verify, monkeypatch):
    real = archinfo.ArchAMD64.__init__

    def moved(self, *arguments, **named):
        real(self, *arguments, **named)
        self.registers = self.registers | {"rsi": self.registers["rdi"]}

    monkeypatch.setattr(archinfo.ArchAMD64, "__init__", moved)
    status, said, _ = verify()
    assert status == 3 and "rsi is at" in said


def test_vex_code_that_means_nothing_to_us_stops_the_verifier(verify, monkeypatch):
    monkeypatch.delitem(irop.operations, "Iop_Add32x4")
    status, said, result = verify("../parity/cases/s000-gcc")
    assert status == 2 and "unsupported behaviour" in said
    (refused,) = result["functions"]["right"]["refused"]
    assert refused["text"] == "paddd xmm0, xmm1" and refused["reason"] == "operation-Add32x4"


def test_a_failing_lifter_is_no_verdict(verify, monkeypatch):
    def fails(*_, **__):
        raise pyvex.errors.PyVEXError("injected")

    monkeypatch.setattr("angr.engines.vex.lifter.pyvex.lift", fails)
    status, said, result = verify()
    assert status == 3 and "injected" in said and "no verdict" in said and not result


# --------------------------------------------------------------------- graphs


def test_without_networkx_nothing_is_found(verify, monkeypatch):
    def fails(*_):
        raise networkx.NetworkXError("injected")

    monkeypatch.setattr(networkx, "strongly_connected_components", fails)
    status, said, result = verify("bitflip-small-x86")
    assert status == 3 and "injected" in said and not result


# ------------------------------------------------------------------- packages


def test_each_part_declares_the_packages_that_it_loads():
    """What a module imports directly is in the extra that people install for it."""
    extras = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["optional-dependencies"]
    named = {part: {re.split(r"[=<>\[ ]", line)[0].lower() for line in lines} for part, lines in extras.items()}
    owner = {"elftools": "pyelftools"}
    users = {
        "lift": ("lift", "semantics", "operations", "instructions", "loops", "search", "run", "learn", "refine", "verify"),
        "emulate": ("engines", "image", "instructions", "native", "tracing"),
        "parity": ("decoding", "image"),
    }
    known = {"angr", "archinfo", "bitwuzla", "capstone", "claripy", "cle", "elftools", "networkx", "pyvex", "unicorn", "z3"}
    for part, modules in users.items():
        for module in modules:
            source = (ROOT / "src" / "invexalign" / f"{module}.py").read_text()
            used = {name.split(".")[0] for name in re.findall(r"^\s*(?:import|from) ([\w.]+)", source, re.MULTILINE)} & known
            missing = {owner.get(name, name) for name in used} - named[part]
            # angr fixes the versions of its own parts, and asks for them by itself.
            asked = {re.split(r"[=<>!~;\[ ]", line)[0].lower() for line in importlib.metadata.requires("angr") or []}
            assert missing <= (asked if "angr" in named[part] else set()), (part, module)


def test_only_one_module_reads_elf_files():
    readers = [p.name for p in (ROOT / "src" / "invexalign").glob("*.py") if re.search(r"^\s*(from|import) elftools", p.read_text(), re.MULTILINE)]
    assert readers == ["image.py"]
    for folder in ("src/invexalign", "parity"):
        for path in (ROOT / folder).glob("*.py"):
            assert not re.search(r"unpack_from\(\"<(?:IIQQ|HH)", path.read_text()), path


def test_the_two_users_of_an_image_see_the_same_bytes():
    path = ROOT / "parity" / "binaries" / "tsvc-gcc-O3"
    file = image.load(path.read_bytes())
    symbol = file.symbol("s000")
    lines = list(decoding.decode(file.code(symbol), symbol.address))
    assert b"".join(line.encoding for line in lines) == file.code(symbol)
    assert SYSV.isa == file.isa and engines.PAGE == 4096
