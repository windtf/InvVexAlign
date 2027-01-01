"""Functions that write over their own code, or over a constant that they read. The programs are in fixtures/src/itself.c.

A proof takes both for what the file says, so it would be about another program. A strict contract keeps all stores away
from there, and that is a part of the claim. A historical contract says nothing about it. Every function here is about to
return 1, and one with "two" in its name makes that a 2 before it gets there. A proof that it is equal to ``one`` would
be wrong wherever a program may change its code.

The lifter refuses such a store if it knows where it goes. That can depend on where a block begins. So a check of saved
evidence must not take the borders from the evidence, or else a border hides the store. If only a run shows where the
store goes, the tests may find it, and the check runs them again. A store for one input out of 2**32 escapes the tests. So
the solver has to rule out every such store, in a proof and in every check of one.
"""

import hashlib
import re
from dataclasses import replace

import pytest
import unicorn
import unicorn.x86_const
from building import ARM, BUILD, ROOT, X86, described
from evidence import edit, reseal

import invexalign.lifting.lift
import invexalign.run
from invexalign.cli import main
from invexalign.execution import image
from invexalign.lifting.lift import IMAGE_BASES, lift, lift_symbol, open_binary
from invexalign.model import isa
from invexalign.model.case import from_mapping, load
from invexalign.model.contract import HISTORICAL, Contract, Party, Problem, Region
from invexalign.model.graph import Edge, make_graph
from invexalign.model.machine import CONSTANTS_KEY, PUBLIC, Access, Function
from invexalign.model.traces import FOUND
from invexalign.proof import bundle
from invexalign.proof.outcome import EQUIVALENT, UNDECIDED
from invexalign.proof.recheck import recheck
from invexalign.proof.rules import EQUIVALENCE, Rules, claim_of
from invexalign.run import run
from invexalign.smt.smtlib import Assertion
from invexalign.smt.solver import SAT, UNSAT, Budget
from invexalign.smt.terms import FALSE, TRUE, and_, bv, eq, evaluate, not_, var

#: How the function gets to the address, and what the tool calls the store then. The lifter sees only the first one by itself.
WAYS = {
    "at_once": "store-to-fixed-address",
    "after_a_jump": "store-to-its-own-code",
    "through_the_stack": "store-to-its-own-code",
    "in_a_loop": "store-to-its-own-code",
    "as_a_constant": "store-to-its-own-constants",
}
NAMES = [f"{number}_{way}" for way in WAYS for number in ("one", "two")]
BOTH = pytest.mark.parametrize("on", [X86, ARM])


def compared(on, name, profile="historical"):
    """One of them with the function that returns 1. Nobody looks at memory afterwards, so only the result counts."""
    more = {"memory": "ignored"} if profile == "historical" else {}
    return from_mapping(described((on, "itself.so", name), (on, "itself.so", "one"), {"N": 32}, [], returns=32, profile=profile, **more), ROOT)


def full_check(folder, capsys):
    capsys.readouterr()
    return main(["recheck", str(folder), "--regenerate", "--jobs", "1"]), capsys.readouterr().out


@pytest.fixture
def older(monkeypatch):
    """The tool as it was when it asked nobody where a store goes, and did not look at the stores of a test run either."""

    def use(borders=()):
        with monkeypatch.context() as here:
            here.setattr(Function, "overwritten", lambda *_: "", raising=False)
            here.setattr(Rules, "_intact", lambda *_: iter(()), raising=False)
            here.setattr(bundle, "SCHEMA", 5)
            here.setattr(invexalign.run, "lift_symbol", lambda project, symbol, abi, contract: lift_symbol(project, symbol, abi, contract, borders))
            yield

    return use


def proved(older, solver, case, folder, borders=()):
    """The evidence that such a version would have written."""
    for _ in older(borders):
        outcome = run(case, solver, jobs=1)
        assert outcome.verdict == EQUIVALENT, outcome.reason
        bundle.write(outcome, case, folder)
    return folder


@pytest.mark.parametrize("name", ["one", *NAMES])
def test_what_they_do_where_a_program_may_change_its_code(name):
    """An emulator that allows it. This is on x86-64 only, because an AArch64 processor may go on with the old instruction for a while."""
    data = (BUILD / X86 / "itself.so").read_bytes()
    file, machine = image.load(data), unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_64)
    base, back, stack = IMAGE_BASES[0], 0x100000, 0x200000
    for start, size in ((base, 0x10000), (back, 0x1000), (stack, 0x1000)):
        machine.mem_map(start, size, unicorn.UC_PROT_ALL)
    for segment in file.segments:
        machine.mem_write(base + segment.address, segment.contents)
    machine.mem_write(stack + 0x800, back.to_bytes(8, "little"))
    machine.reg_write(unicorn.x86_const.UC_X86_REG_RSP, stack + 0x800)
    machine.emu_start(lift(BUILD / X86 / "itself.so", name, isa.SYSV).address, back)
    assert machine.reg_read(unicorn.x86_const.UC_X86_REG_EAX) == (2 if name.startswith("two") else 1)


@BOTH
@pytest.mark.parametrize("profile", ["historical", "strict"])
@pytest.mark.parametrize("name", NAMES)
def test_there_is_no_proof(on, name, profile, bitwuzla):
    outcome = run(compared(on, name, profile), bitwuzla, jobs=1)
    assert outcome.verdict == UNDECIDED
    if profile == "historical":
        assert outcome.kind == "unsupported" and f"unsupported behaviour in {name}" in outcome.reason
        assert f"{WAYS[name[4:]]} at +0x" in outcome.reason
    else:
        assert outcome.kind in ("unsupported", "safety")


@BOTH
@pytest.mark.parametrize("name", NAMES)
def test_the_full_check_takes_the_genuine_evidence(on, name, bitwuzla, tmp_path, capsys):
    case = compared(on, name)
    bundle.write(run(case, bitwuzla, jobs=1), case, tmp_path / "bundle")
    status, said = full_check(tmp_path / "bundle", capsys)
    assert status == 0 and "ACCEPTED: UNKNOWN" in said, said


@BOTH
@pytest.mark.parametrize("borders", ["before the store", "everywhere"])
@pytest.mark.parametrize("name", ["one_at_once", "two_at_once"])
def test_a_border_in_the_evidence_hides_nothing(on, name, borders, older, bitwuzla, tmp_path, capsys):
    """Somebody lifts the function with another block from the store on, or from each instruction. Then there is a proof."""
    case = compared(on, name)
    [refusal] = lift(case.left.binary, name, case.left.abi).refusals
    places = [int(refusal.at, 16)] if borders == "before the store" else range(256)
    folder = proved(older, bitwuzla, case, tmp_path / "bundle", borders=places)
    status, said = full_check(folder, capsys)
    assert status == 1 and "does not support its verdict" in said
    assert "lifting the left binary again gives different block semantics: another list of refused instructions" in said


def refuted(report):
    """The questions about its own code that the solver answers with sat. The check has nothing else to say against the evidence."""
    found = [re.fullmatch(r"(code-\S+) needs unsat and got sat, so there is no proof of (\w+)", problem) for problem in report.problems]
    assert all(found), report.problems
    return {match[1] for match in found if match[2] == EQUIVALENCE}


@BOTH
@pytest.mark.parametrize("pinned", [False, True], ids=["the bundle alone", "with the case"])
@pytest.mark.parametrize("name", [name for name in NAMES if not name.endswith("at_once")])
def test_a_proof_from_a_version_that_did_not_look(on, name, pinned, older, bitwuzla, tmp_path):
    """There is no border in the wrong place here. The jump and the loop are in the program."""
    case = compared(on, name)
    folder = proved(older, bitwuzla, case, tmp_path / "bundle")
    report = recheck(folder, bitwuzla, jobs=1, case=case if pinned else None)
    assert not report.accepted and report.verdict == EQUIVALENT
    assert refuted(report) and refuted(report) <= {*report.added}


@BOTH
@pytest.mark.parametrize("pinned", [False, True], ids=["the bundle alone", "with the case"])
@pytest.mark.parametrize("name", [name for name in NAMES if not name.endswith("at_once")])
def test_the_tests_of_a_proof_find_it_without_the_solver(on, name, pinned, older, bitwuzla, tmp_path, monkeypatch):
    case = compared(on, name)
    folder = proved(older, bitwuzla, case, tmp_path / "bundle")
    monkeypatch.setattr(Rules, "_intact", lambda *_: iter(()))
    report = recheck(folder, bitwuzla, jobs=1, case=case if pinned else None)
    assert not report.accepted and report.verdict == EQUIVALENT
    [said] = report.problems
    assert said.startswith("the proof is about the code in the file") and f"{WAYS[name[4:]]} at +0x" in said


# ----------------------------------------------------- a store that no test meets

MAGIC = 0x1BADB002
COMPARE_AND_SKIP = bytes.fromhex("81ff") + MAGIC.to_bytes(4, "little")
#: The function that gets other instructions, how many bytes from its start on stay, the new ones, and where the store is then.
RARE = {
    "code": ("two_after_a_jump", 7, COMPARE_AND_SKIP + bytes.fromhex("7504 c6420102"), "+0xf"),
    "constants": ("two_as_a_constant", 7, COMPARE_AND_SKIP + bytes.fromhex("7503 c60202"), "+0xf"),
}
IGNORED = {"historical": {"memory": "ignored"}, "strict": {}}
KINDS_OF_RARE = pytest.mark.parametrize("what", RARE)


@pytest.fixture
def rare(tmp_path):
    """A function that returns 1, unless EDI is the magic number. Then it changes the 1 to a 2 first, in its code or in the constant that it reads.

    The instructions fill exactly the place of other ones, in a copy of the library. So no fixture has to be built.
    """

    def make(what, profile="historical"):
        name, kept, instructions, _ = RARE[what]
        data = bytearray((BUILD / X86 / "itself.so").read_bytes())
        file = image.load(bytes(data))
        function = file.symbol(name)
        segment = file.segment(function.address)
        first = segment.offset + function.address - segment.address + kept
        data[first : first + len(instructions)] = instructions
        library = tmp_path / f"rare-{what}.so"
        library.write_bytes(data)
        case = described((X86, "itself.so", name), (X86, "itself.so", "one"), {"N": 32}, [], returns=32, profile=profile, **IGNORED[profile])
        case["left"] |= {"binary": str(library), "sha256": hashlib.sha256(data).hexdigest()}
        return from_mapping(case, ROOT)

    return make


def lifted(case):
    sides = zip((case.left, case.right), IMAGE_BASES, strict=True)
    return case.problem(*(lift(side.binary, side.symbol, side.abi, base, case.contract) for side, base in sides))


def questions_about_code(problem):
    """All of them for a graph that lists every way through both functions."""
    left, right = (ways_through(party.function) for party in problem.parties)
    rules = Rules(problem, make_graph(Edge(one, other) for one in left for other in right), {})
    return [o for o in rules.all() if o.kind == "code"]


def ways_through(function, path=("entry",)):
    following = function.successors(path[-1])
    return [way for location in following for way in ways_through(function, (*path, location))] if following else [path]


@KINDS_OF_RARE
def test_the_rare_function_is_what_it_should_be(rare, what):
    """An emulator that lets a program change its code. Only the magic number makes a difference."""
    case = rare(what)
    file, machine = image.load(case.left.binary.read_bytes()), unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_64)
    base, back, stack = IMAGE_BASES[0], 0x100000, 0x200000
    for start, size in ((base, 0x10000), (back, 0x1000), (stack, 0x1000)):
        machine.mem_map(start, size, unicorn.UC_PROT_ALL)
    results = {}
    for number in (0, 1, MAGIC - 1, MAGIC + 1, MAGIC):
        for segment in file.segments:
            machine.mem_write(base + segment.address, segment.contents)
        machine.ctl_remove_cache(base, base + 0x10000)
        machine.mem_write(stack + 0x800, back.to_bytes(8, "little"))
        machine.reg_write(unicorn.x86_const.UC_X86_REG_RSP, stack + 0x800)
        machine.reg_write(unicorn.x86_const.UC_X86_REG_EDI, number)
        machine.emu_start(base + file.symbol(case.left.symbol).address, back)
        results[number] = machine.reg_read(unicorn.x86_const.UC_X86_REG_EAX)
    assert results == {0: 1, 1: 1, MAGIC - 1: 1, MAGIC + 1: 1, MAGIC: 2}


@KINDS_OF_RARE
def test_a_rare_store_over_its_own_code_is_a_question_of_its_own(rare, what):
    """The question belongs to the claim of equivalence. What it calls impossible happens for the magic number, and for no other."""
    [question] = questions_about_code(lifted(rare(what)))
    assert (question.kind, question.expect, question.refs["side"], question.refs["instruction"]) == ("code", UNSAT, "L", RARE[what][3])
    assert claim_of(question.kind, HISTORICAL) == EQUIVALENCE

    def happens(number):
        return all(evaluate(a.term, {"L.rdi": number}) for a in question.situation)

    assert [n for n in (0, 1, 2, MAGIC - 1, MAGIC, MAGIC + 1, 2**32 - 1) if happens(n)] == [MAGIC]


@KINDS_OF_RARE
def test_a_rare_store_over_its_own_code_is_found_without_a_test(rare, bitwuzla, what):
    [question] = questions_about_code(lifted(rare(what)))
    answer = bitwuzla.check(question.assertions, Budget(), want=[var("N", 32)])
    assert (answer.status, answer.values) == (SAT, (MAGIC,))


@KINDS_OF_RARE
@pytest.mark.parametrize("profile", ["historical", "strict"])
def test_nobody_proves_a_function_that_rarely_writes_over_its_own_code(rare, bitwuzla, what, profile):
    outcome = run(rare(what, profile), bitwuzla, jobs=1)
    assert outcome.verdict == UNDECIDED, outcome.reason
    planned = [pair for pair in outcome.pairs if pair.sample.split != FOUND]
    assert planned and all(pair.sample.inputs["N"] != MAGIC for pair in planned)
    if profile == "historical":
        assert outcome.kind == "unsupported"
        assert f"with N = {MAGIC:#x}: store-to-its-own-{what} at {RARE[what][3]}" in outcome.reason


@KINDS_OF_RARE
@pytest.mark.parametrize("pinned", [False, True], ids=["the bundle alone", "with the case"])
def test_the_check_refuses_older_evidence_about_such_a_function(rare, older, bitwuzla, tmp_path, capsys, what, pinned):
    """Its tests show nothing, and so an earlier version accepted it. The evidence is genuine, and only lacks a question."""
    case = rare(what)
    folder = proved(older, bitwuzla, case, tmp_path / "bundle")
    for _ in older():
        assert recheck(folder, bitwuzla, jobs=1).accepted
    report = recheck(folder, bitwuzla, jobs=1, case=case if pinned else None)
    [question] = report.added
    assert not report.accepted and question.startswith("code-")
    assert refuted(report) == {question}
    status, said = full_check(folder, capsys)
    assert status == 1 and report.problems[0] in said


def test_evidence_of_today_may_not_leave_the_question_out(rare, older, bitwuzla, tmp_path):
    folder = proved(older, bitwuzla, rare("code"), tmp_path / "bundle")
    edit("result.json", lambda result: result.update(schema=bundle.SCHEMA))(folder)
    reseal(folder)
    problems = recheck(folder, bitwuzla, jobs=1).problems
    assert any(re.fullmatch("the obligation code-.* is missing", problem) for problem in problems), problems


@pytest.mark.parametrize("name", ["paper_example", "s000-gcc", "s122-llvm"])
def test_the_comparisons_of_the_paper_leave_their_code_alone(name, bitwuzla):
    """The array of the first one can be anywhere, as far as the claim of its authors goes. The other two have arrays at fixed addresses."""
    outcome = run(load(ROOT / "benchmarks" / "pldi19" / f"{name}.toml"), bitwuzla)
    assert outcome.verdict == EQUIVALENT, outcome.reason
    asked = [c for c in outcome.attempt.checked if c.obligation.kind == "code"]
    assert {c.obligation.refs["side"] for c in asked} == {"L", "R"} and all(c.holds for c in asked)


# ------------------------------------------------------ what counts as its own


def anywhere(function, *regions):
    contract = Contract((), regions=regions, returns=32, profile=HISTORICAL)
    return Problem(contract, Party("L", function, isa.SYSV, {}), Party("R", function, isa.SYSV, {}))


def with_a_constant():
    return lift_symbol(open_binary(BUILD / X86 / "itself.so", isa.SYSV, IMAGE_BASES[0]), "two_as_a_constant", isa.SYSV)


def test_the_question_and_the_tests_mean_the_same_bytes():
    function = with_a_constant()
    problem, [(number, data)] = anywhere(function), function.constants
    ends = [function.address, function.address + len(function.code), number, number + len(data)]
    for size in (1, 4, 16):
        for address in {end + distance for end in ends for distance in range(-size - 1, size + 2)}:
            touched = problem.overwrites(problem.parties[0], Access(0, "+0x0", "store", PUBLIC, bv(address, 64), size, TRUE))
            assert touched.value == bool(function.overwritten(address, size)), hex(address)


@BOTH
def test_a_lifted_function_has_all_of_it_in_its_image(on):
    abi = isa.SYSV if on == X86 else isa.AAPCS64
    project = open_binary(BUILD / on / "itself.so", abi, IMAGE_BASES[0])
    for name in NAMES:
        function = lift_symbol(project, name, abi)
        assert function.granted and all(function.covered_by_image(place) for _, place in function.granted)


def test_a_constant_outside_of_the_image_is_kept_apart_from_the_memory_as_well():
    function, elsewhere = with_a_constant(), 0x900000
    function = replace(function, constants=((elsewhere, bytes(4)),))
    problem = anywhere(function, Region("buffer", var("P", 64), bv(8, 32), 1, 1))
    conditions = {a.note: a.term for a in problem.assumptions()}
    apart = conditions[f"L: buffer is disjoint from its constants at {elsewhere:#x}"]
    assert [evaluate(apart, {"P": elsewhere + distance}) for distance in (-8, -7, 3, 4)] == [True, False, False, True]
    assert f"L: private stack is disjoint from its constants at {elsewhere:#x}" in conditions


def storing_at(pointer, *regions):
    """The question about the store of a function that writes where X points to, without any condition on its inputs."""
    problem = anywhere(with_a_constant(), *regions)
    store = Access(0, "+0x0", "store", PUBLIC, pointer, 4, TRUE)
    left = problem.parties[0]
    return and_(problem.overwrites(left, store), not_(problem.handed_over(left, store)))


def test_only_the_buffer_of_the_store_itself_excuses_it():
    """Another region says nothing about the store, not even where it goes on at the first address after the last one."""
    code, x, y = with_a_constant().address, var("X", 64), var("Y", 64)
    unrelated = storing_at(x, Region("unrelated", y, bv(1, 32), 1, 1))
    assert all(evaluate(unrelated, {"X": code, "Y": place}) for place in (0, code, 2**64 - 1))
    fixed_base = storing_at(x, Region("fixed", bv(2**64 - 1, 64), x, 2, 1))
    assert evaluate(fixed_base, {"X": code})
    buffer = storing_at(x, Region("buffer", x, bv(1, 32), 4, 4))
    assert not any(evaluate(buffer, {"X": place}) for place in (code, code + 1, 2**64 - 4))
    assert evaluate(storing_at(x, Region("buffer", x, bv(1, 32), 4, 4, writable=False)), {"X": code})


def test_a_store_through_a_pointer_is_refused_whatever_another_region_does(bitwuzla):
    """A caller can hand over the address of the return instruction in X. The other region reaches over the end of memory then."""
    for region in (
        {"name": "unrelated", "base": "Y", "count": 1, "stride": 1},
        {"name": "fixed", "address": 2**64 - 1, "count": "X", "stride": 2},
    ):
        case = described((X86, "places.so", "double_with_a_note"), (X86, "places.so", "double_without_a_note"), {"X": 64, "Y": 64}, [], returns=64)
        case["contract"] |= {"profile": "historical", "memory": "ignored", "regions": [region]}
        [question] = questions_about_code(lifted(from_mapping(case, ROOT)))
        pinned = [Assertion(eq(var("Y", 64), bv(2**64 - 1, 64)))]
        assert bitwuzla.check([*question.assertions, *pinned], Budget()).status == SAT


@KINDS_OF_RARE
@pytest.mark.parametrize("pinned", [False, True], ids=["the bundle alone", "with the case"])
def test_evidence_cannot_leave_out_what_a_function_must_not_change(rare, older, bitwuzla, tmp_path, what, pinned):
    """Without its code or its constants there would be nothing that a store could hit."""
    case = rare(what)
    folder = proved(older, bitwuzla, case, tmp_path / "bundle")
    edit("functions/left.json", lambda function: function.pop({"code": "code", "constants": CONSTANTS_KEY}[what]))(folder)
    for schema in (1, 5, bundle.SCHEMA):
        edit("result.json", lambda result, schema=schema: result.update(schema=schema))(folder)
        reseal(folder)
        report = recheck(folder, bitwuzla, jobs=1, case=case if pinned else None)
        assert not report.accepted and "cannot read the evidence" in report.problems[0], schema


@pytest.mark.parametrize(("distance", "allowed"), [(-8, True), (-7, False), (0, False)])
def test_no_contract_can_name_the_code_as_memory(distance, allowed):
    """The lifter refuses such a case. Evidence could still speak of one, and then its contract allows nothing."""
    function = with_a_constant()
    place = Region("table", bv(function.constants[0][0] + distance, 64), bv(8, 32), 1, 1)
    assert (FALSE in [a.term for a in anywhere(function, place).assumptions()]) == (not allowed)


@pytest.mark.parametrize(
    ("abi", "name", "reason"),
    [
        (isa.SYSV, "refused_store_to_fixed_address_1", "store-to-fixed-address"),
        (isa.SYSV, "refused_load_from_fixed_address_1", "load-from-fixed-address"),
        (isa.AAPCS64, "refused_store_to_fixed_address_1", "store-to-fixed-address"),
        (isa.AAPCS64, "refused_load_from_fixed_address_1", "load-from-fixed-address"),
    ],
)
def test_what_is_refused_once_is_refused_again(abi, name, reason):
    """AArch64 needs two instructions for an address like this. A block that began with the second would not show it."""
    file = BUILD / abi.isa / "samples.so"
    saved = lift(file, name, abi)
    [refusal] = saved.refusals
    assert refusal.reason == reason
    assert again(file, abi, saved) == saved
    apart = lift(file, name, abi, cuts=range(64))
    assert [(r.at, r.reason) for r in apart.refusals] == ([(refusal.at, reason)] if abi.isa == X86 else [])
    if abi.isa == ARM:
        assert again(file, abi, apart) == saved != apart


def test_more_borders_alone_change_nothing():
    """An earlier version of the lifter began more blocks. If they hide nothing, its evidence still counts."""
    file = BUILD / X86 / "bitflip.so"
    alone, earlier = (lift(file, "flip_words", isa.SYSV, cuts=cuts) for cuts in ((), range(256)))
    assert len(earlier.blocks) > len(alone.blocks)
    assert again(file, isa.SYSV, earlier) == earlier and again(file, isa.SYSV, alone) == alone


def again(file, abi, saved):
    return invexalign.lifting.lift.lift_again(file, saved.symbol, abi, IMAGE_BASES[0], Contract(()), saved)


def test_which_bytes_count():
    """Only a store that touches one of them does."""
    function = lift_symbol(open_binary(BUILD / X86 / "itself.so", isa.SYSV, IMAGE_BASES[0]), "two_as_a_constant", isa.SYSV)
    [(number, data)] = function.constants
    assert int.from_bytes(data, "little") == 1
    end = function.address + len(function.code)
    for kind, first, last in (("code", function.address, end), ("constants", number, number + 4)):
        assert [function.overwritten(first + at, 4) for at in (-4, -3, 0)] == ["", kind, kind]
        assert [function.overwritten(last + at, 4) for at in (-4, -1, 0)] == [kind, kind, ""]
    assert not function.overwritten(function.address, 0) and function.overwritten(0, 2**64) == "code"
