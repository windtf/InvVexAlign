"""Section 6.1: each byte of code is lifted once, every way out is there, and what is not modelled is written down.

The programs are the 118 functions of the paper's 59 comparisons, unless a test needs something
that none of them has.
"""

import functools
import itertools
import json
import re

import pytest
from building import PLDI19, ROOT, prepare_case, verdict
from capstone import CS_OP_MEM

from invexalign.execution import image
from invexalign.lifting import instructions as listing
from invexalign.lifting.lift import IMAGE_BASES, open_binary
from invexalign.model import isa
from invexalign.model.case import load
from invexalign.model.machine import ENTRY, EXIT, Check, Load, Store
from invexalign.proof.bundle import write
from invexalign.proof.outcome import EQUIVALENT, UNDECIDED
from invexalign.smt.solver import UNSAT
from invexalign.smt.terms import variables

ORIGINALS = sorted(p.stem for p in PLDI19.glob("*.toml") if not re.search(r"-(sum|wrong-\w+)$", p.stem))


@functools.cache
def prepared(name):
    return prepare_case(PLDI19 / f"{name}.toml")


def sides(name):
    made, problem = prepared(name)
    return [(getattr(made, side), party.function) for side, party in zip(("left", "right"), problem.parties, strict=True)]


def test_all_59_comparisons_are_here():
    assert len(ORIGINALS) == 59


# --------------------------------------------------------------- bytes (6.1.1)


def opened(side, function):
    """The image of one side with the function where it was lifted, and a list of its instructions by offset."""
    base = function.address - image.load(side.binary.read_bytes()).symbol(side.symbol).address
    project = open_binary(side.binary, side.abi, base)
    return project, {line.address: line for line in project.arch.capstone.disasm(function.code, 0)}


@pytest.mark.parametrize("name", ORIGINALS)
def test_every_byte_is_decoded_once_and_lifted_once(name):
    """The blocks cover the function without a gap or an overlap, but for the padding that nothing reaches."""
    for side, function in sides(name):
        file = image.load(side.binary.read_bytes())
        assert function.code == file.code(file.symbol(side.symbol))
        project, lines = opened(side, function)
        assert sum(line.size for line in lines.values()) == len(function.code)
        lifted = [int(at, 16) for block in function.blocks.values() for at, _ in block.instructions]
        assert len(lifted) == len(set(lifted)) and set(lifted) <= lines.keys()
        assert {lines[at].mnemonic for at in lines.keys() - set(lifted)} <= {"nop", "xchg"}, (side.symbol, name)
        for location, block in function.blocks.items():
            if location != ENTRY:
                here = [lines[int(at, 16)] for at, _ in block.instructions]
                assert location == f"+{here[0].address:#x}"
                # VEX saw the same bytes, and agrees about where each instruction begins and how long it is.
                irsb = project.factory.block(function.address + here[0].address, size=sum(line.size for line in here), opt_level=0).vex
                marks = [(s.addr - function.address, s.len) for s in irsb.statements if s.tag == "Ist_IMark"]
                assert marks == [(line.address, line.size) for line in here]
                assert all(line.address + line.size == following.address for line, following in itertools.pairwise(here))


def fixed_address(line, function):
    """Where an x86-64 instruction finds its operand in memory if no register decides that, and otherwise -1."""
    [place] = [operand.mem for operand in line.operands if operand.type == CS_OP_MEM]
    names = {line.reg_name(part) for part in (place.base, place.index) if part}
    return -1 if names - {"rip"} else place.disp + (function.address + line.address + line.size if names else 0)


@pytest.mark.parametrize("name", ORIGINALS)
def test_every_way_out_is_there(name):
    """Wherever VEX lets a block go, the lifted block can go, and nowhere else.

    An address that has to be aligned is a condition, even in the many places where VEX does not mention it.
    """
    for side, function in sides(name):
        project, lines = opened(side, function)
        for location, block in function.blocks.items():
            if location == ENTRY:
                continue
            here = [lines[int(at, 16)] for at, _ in block.instructions]
            irsb = project.factory.block(function.address + here[0].address, size=sum(line.size for line in here), opt_level=0).vex
            ways = [(s.dst.value, s.jumpkind) for s in irsb.statements if s.tag == "Ist_Exit"]
            targets = {f"+{address - function.address:#x}" for address, kind in ways if kind == "Ijk_Boring"}
            targets.add(EXIT if irsb.jumpkind == "Ijk_Ret" else f"+{irsb.next.con.value - function.address:#x}")
            assert {leave.target for leave in block.exits} == targets, (side.symbol, location)
            faults = [kind for _, kind in ways if kind != "Ijk_Boring"]
            wanting = [line for line in here if listing.correction(side.abi.isa, line).alignment > 1]
            assert set(faults) <= {"Ijk_SigSEGV"} and len(faults) <= len(wanting)
            checked = {int(e.at, 16) for e in block.events if isinstance(e, Check) and "aligned" in e.fault}
            assert checked == {line.address for line in wanting if fixed_address(line, function) % 16 != 0}


# -------------------------------------------------------- widths and parts (6.1.3)


@pytest.mark.parametrize("abi", [isa.SYSV, isa.AAPCS64], ids=lambda abi: abi.isa)
def test_a_register_and_its_parts_have_one_state(abi):
    """The state has the widest form of each register, and every other name is a view of its lower bits."""
    names = set(abi.registers)
    for narrow, wide in (("eax", "rax"), ("xmm3", "ymm3")) if abi is isa.SYSV else (("w3", "x3"), ("s3", "q3"), ("d3", "q3")):
        assert narrow not in names and abi.view(narrow)[0] == wide and abi.view(narrow)[1] < abi.registers[wide]
    widths = {abi.registers[name] for name in names}
    assert widths >= ({64, 256} if abi is isa.SYSV else {64, 128})


def test_no_term_of_a_kernel_forgets_its_width():
    """Every register that a block names has the width that the calling convention gives it, and so has every value written."""
    seen = set()
    for name in ORIGINALS:
        for side, function in sides(name):
            registers = side.abi.registers
            for block in function.blocks.values():
                loaded = {e.result.param: 8 * e.size for e in block.events if isinstance(e, Load)}
                terms = [t for e in block.events for t in e.terms] + [t for leave in block.exits for t in (leave.guard, *leave.registers.values())]
                for part, found in variables(*terms).items():
                    wanted = {**registers, "pc": 64, **loaded}[part]
                    assert (found if isinstance(found, int) else found.sort) == wanted, (name, part)
                for leave in block.exits:
                    for register, value in leave.registers.items():
                        assert value.sort == registers.get(register, 64), (name, register)
                        seen.add(value.sort)
                seen |= {e.value.sort for e in block.events if isinstance(e, Store)}
    assert seen >= {32, 64, 128, 256}


# ----------------------------------------------- what is not supported (6.1.5)


@functools.cache
def calling(name):
    return load(ROOT / "cases" / f"{name}.toml")


CALLS = {name: functools.partial(calling, name) for name in ("rare-syscall", "rare-syscall-cross", "dead-syscall", "dead-syscall-cross")}


def saved(name, folder):
    """What the evidence says about the only instruction in the comparison that is not supported."""
    found, made = verdict(CALLS[name]), calling(name)
    write(found, made, folder / name)
    sides = json.loads((folder / name / "result.json").read_text())["functions"]
    assert "refused" not in sides["left"]
    [refused] = sides["right"]["refused"]
    return found, made, sides["right"], refused


@pytest.mark.parametrize("name", CALLS)
def test_an_unsupported_instruction_is_written_down(tmp_path, name):
    """The side, ISA, symbol, both addresses, bytes, operands, lifted code, condition and reason."""
    _, made, side, refused = saved(name, tmp_path)
    arm = made.right.abi is isa.AAPCS64
    assert (side["isa"], side["symbol"]) == (made.right.abi.isa, made.right.symbol)
    assert (refused["text"], refused["reason"]) == (("svc #0", "svc") if arm else ("syscall", "syscall"))
    file = image.load(made.right.binary.read_bytes())
    linked, offset = file.symbol(made.right.symbol).address, int(refused["at"], 16)
    assert int(refused["address"], 16) == IMAGE_BASES[1] + linked + offset
    assert bytes.fromhex(refused["bytes"]) == file.read(linked + offset, 4 if arm else 2)
    assert refused["lifted"][-1].endswith("Ijk_Sys_syscall") and f"IMark({refused['address']}, " in refused["lifted"][0]
    count, pointer = ("x1", "x0") if arm else ("rsi", "rdi")
    never = f"(not (= ((_ extract 1 0) {pointer}) #b00))"
    rarely = f"(= ((_ extract 31 0) {count}) #x{40000:08x})"
    assert refused["reached from"] == [{"block": "+0x0", "when": never if "dead" in name else rarely}]
    # The file with the lifted code says the same.
    lifted = json.loads((tmp_path / name / "functions" / "right.json").read_text())
    assert lifted["refused"] == [refused] and lifted["symbol"] == side["symbol"]


@pytest.mark.parametrize("name", ["rare-syscall", "rare-syscall-cross"])
def test_an_unsupported_instruction_that_can_be_reached_blocks_the_claim(name):
    found = verdict(CALLS[name])
    assert (found.verdict, found.kind) == (UNDECIDED, "unsupported") and "N = 40000" in found.reason


@pytest.mark.parametrize("name", ["dead-syscall", "dead-syscall-cross"])
def test_an_unsupported_instruction_is_only_ignored_if_the_solver_says_that_nothing_gets_there(tmp_path, name):
    found, *_, refused = saved(name, tmp_path)
    assert found.verdict == EQUIVALENT
    # The question is about the first block that leads nowhere else.
    blocks, way = found.problem.parties[1].function.blocks, [refused["at"]]
    way += [name for name, block in blocks.items() if [leave.target for leave in block.exits] == way]
    asked = [c for c in found.attempt.checked if c.obligation.kind == "coverage" and c.obligation.refs["right"][-1] in way]
    assert asked and all(c.answer.status == UNSAT for c in asked)
    assert not any(place in edge.right for edge in found.attempt.graph.edges for place in way)
    folder = tmp_path / name / "obligations"
    listed = {entry["id"]: entry for entry in json.loads((folder / "index.json").read_text())["obligations"]}
    for question in asked:
        entry = listed[question.obligation.id]
        assert entry["expected"] == UNSAT and (folder / entry["file"]).read_text() == question.text
