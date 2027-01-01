"""Conditions at the end: what has to hold between two final states that are not equal.

``contract.ensure`` is the counterpart of ``contract.assume``. A person can write down one step of a
proof with both of them: if the two states are related like this at the start of a loop, then they are
related like that after one pass through each body. The original has a program for such steps,
``stoke_obligation_check``. The programs are in fixtures/src/conditions.c.
"""

import copy
import dataclasses
import functools
import json
import re

import pytest
from building import ARM, ROOT, X86, altered, away_from_the_code, described, relift

from invexalign import bundle
from invexalign.case import CaseError, MemoryPlan, from_mapping
from invexalign.confirm import AGREES
from invexalign.recheck import recheck
from invexalign.replay import rerun
from invexalign.run import run
from invexalign.solver import SAT, UNSAT, find_bitwuzla
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED

BEFORE = {"profile": "historical", "ends": "before the return"}
ON = {"x86-64": (X86, X86), "AArch64": (ARM, ARM), "x86-64 and AArch64": (X86, ARM)}
FIRST = {X86: ("rdi", "rsi"), ARM: ("x0", "x1")}


def pair(left, right, ensure, on="x86-64", places=None, clobbers=(), tests=None, **contract):
    """What the case file says. Without other places the inputs are in the argument registers, and X alone is an input."""
    inputs = contract.pop("inputs", {"X": 64})
    found = described(*((isa, "conditions.so", symbol) for isa, symbol in zip(ON[on], (left, right), strict=True)), {}, [], ensure=ensure, **contract)
    found["contract"]["inputs"] = inputs
    for number, side in enumerate(("left", "right")):
        found[side]["arguments"] = places[number] if places else dict(zip(inputs, FIRST[ON[on][number]], strict=False))
        if clobbers:
            found[side]["clobbers"] = list(clobbers)
    return found | ({"tests": tests} if tests else {})


def bytes_at(memory, address, count):
    """The number that some bytes of memory hold, as SMT-LIB writes it."""
    one = [f"(select {memory} (bvadd {address} #x{n:016x}))" for n in reversed(range(count))]
    return functools.reduce(lambda high, low: f"(concat {high} {low})", one)


def written(memory, address, value):
    """Memory after a store of 32 bits."""
    for n in range(4):
        memory = f"(store {memory} (bvadd {address} #x{n:016x}) ((_ extract {8 * n + 7} {8 * n}) {value}))"
    return memory


RESULTS = {"x86-64": ("L.rax", "R.rax"), "AArch64": ("L.x0", "R.x0"), "x86-64 and AArch64": ("L.rax", "R.x0")}


def in_proportion(left, right, on="x86-64", factors=(3, 2), name="three of these are two of those", **more):
    """Some multiple of one result is some multiple of the other."""
    one, other = (f"(bvmul #x{factor:016x} {result})" for factor, result in zip(factors, RESULTS[on], strict=True))
    return pair(left, right, {name: f"(= {one} {other})"}, on, **more)


LANES = "(= ((_ extract {0} {1}) L.xmm0) ((_ extract {2} {3}) R.xmm0))"
REVERSED = {f"lane {n} is lane {3 - n}": LANES.format(32 * n + 31, 32 * n, 127 - 32 * n, 96 - 32 * n) for n in range(4)}
VECTORS = {"inputs": {"A": 128, "B": 128}, "places": [{"A": "xmm0", "B": "xmm1"}] * 2}

MEMORY = {"inputs": {"P": 64, "V": 32}, "memory": "ignored", "profile": "historical"}
MEMORY_AWAY_FROM_THE_CODE = {**MEMORY, "assume": away_from_the_code("P")}
ONE_WORD_MORE = {"the right one has written a word more": f"(= {written('L.public', '(bvadd P #x0000000000000004)', 'V')} R.public)"}

BOTH_LEAVE = "(and (= L.edx #x00000001) (= R.edx #x00000001))"


def counting(right, way, then):
    """One pass through a loop that counts down. The functions say which way they went, and the condition is about one way."""
    return pair("count_down", right, {"for one way": f"(=> {way} {then})"}, inputs={"N": 64}, places=[{"N": "rcx"}] * 2, tests={"values": {"N": [0, 1, 2, 9]}})


#: The pointer is the start of the array plus four times the index, and the sums are equal.
AT_THE_HEAD = {"the pointer follows the index": "(= R.rdi (bvadd L.rdi (bvmul #x0000000000000004 L.rcx)))", "the sums are equal": "(= L.eax R.eax)"}
PASS = {"inputs": {}, "assume": AT_THE_HEAD, "profile": "historical"}
SAVED = {"the stack has what the register has": f"(= {bytes_at('L.stack', 'L.rsp', 8)} R.rax)"}
FLAG = {"the flag is the byte": "(= (concat #b0000000 L.zf) R.al)"}
COUNT = {"inputs": {"N": 32}, "tests": {"values": {"N": [0, 1, 2, 3, 7, 20]}}}
FOUR = {"factors": (4, 1), "name": "four for each one"}
CARRY = {"inputs": {"C": 64}, "places": [{"C": "rcx"}] * 2, "profile": "historical"}

PROVED = {
    **{f"a result that is one and a half times the other, {on}": in_proportion("twice", "thrice", on) for on in ON},
    "the lower halves": pair("twice", "thrice_with_a_dirty_half", {"three to two": "(= (bvmul #x00000003 L.eax) (bvmul #x00000002 R.eax))"}),
    "a flag and a byte": pair("zero_as_a_flag", "zero_as_a_byte", FLAG),
    "a byte and a flag of AArch64": pair(
        "zero_as_a_byte", "zero_as_a_flag", {"the byte is the flag": "(= L.al (concat #b0000000 R.zf))"}, "x86-64 and AArch64"
    ),
    "lanes in the other order": pair("add_lanes", "add_lanes_backwards", REVERSED, **VECTORS),
    **{f"a loop, {on}": in_proportion("count_ones", "count_fours", on, **FOUR, **COUNT) for on in ON},
    **{f"memory but for one word, {on}": pair("write_one", "write_two", ONE_WORD_MORE, on, **MEMORY_AWAY_FROM_THE_CODE) for on in ("x86-64", "AArch64")},
    "one pass through two loops": pair("pass_by_index", "pass_by_pointer", AT_THE_HEAD, places=[{}, {}], **PASS),
    "a value on the private stack": pair("push_it", "move_it", SAVED, clobbers=["rsp"], **BEFORE),
    "a value on the private stack of AArch64": pair(
        "push_it",
        "move_it",
        {"it is there": f"(= {bytes_at('L.stack', 'L.sp', 8)} R.x0)"},
        "AArch64",
        clobbers=["sp"],
        assume={"a store on the stack is no fault": "(= ((_ extract 3 0) L.sp) #x0)"},
        **BEFORE,
    ),
    "the way out of a loop": counting("count_down_again", BOTH_LEAVE, "(= L.rcx #x0000000000000000)"),
    "the way back in a loop": counting("count_down_again", "(or (= L.edx #x00000002) (= R.edx #x00000002))", "(not (= R.rcx #x0000000000000000))"),
    "two ways that do not go together": counting("count_down_again", "(= L.edx (bvadd R.edx #x00000001))", "false"),
    "a flag that is known at entry": pair(
        "add_the_carry", "add_the_carry", {"nothing was added": "(= L.rcx C)"}, **CARRY, assume={"no carry": "(= L.cf #b0)", "none there": "(= R.cf #b0)"}
    ),
    "a part of a register that is known at entry": pair(
        "move_it",
        "thrice",
        {"three to one": "(= (bvmul #x00000003 L.eax) R.eax)"},
        places=[{}, {}],
        inputs={},
        assume={"the lower halves are equal": "(= L.edi R.edi)"},
        profile="historical",
    ),
}

#: Nobody but the condition looks at this memory.
HIDDEN = pair("write_one", "write_two_others", ONE_WORD_MORE, inputs={"P": 64, "V": 32})
HIDDEN["contract"]["regions"] = [{"name": "hidden", "base": "P", "count": 2, "stride": 4, "observable": False}]

DIFFER = {
    "another word where only the condition looks": HIDDEN,
    **{f"wrong for one number, {on}": in_proportion("twice", "thrice_but_at_seven", on, tests={"values": {"X": [5, 6, 7]}}) for on in ON},
    "a dirty upper half": in_proportion("twice", "thrice_with_a_dirty_half"),
    "a flag and the other byte": pair("zero_as_a_flag", "not_zero_as_a_byte", FLAG),
    "lanes in the same order": pair("add_lanes", "add_lanes", REVERSED, **VECTORS),
    "a loop with one more": in_proportion("count_ones", "count_fours_and_a_five", **FOUR, **COUNT),
    "another word": pair("write_one", "write_two_others", ONE_WORD_MORE, **MEMORY),
    "one pass with a wrong step": pair("pass_by_index", "pass_by_long_pointer", AT_THE_HEAD, places=[{}, {}], **PASS),
    "another value on the private stack": pair("push_another", "move_it", SAVED, clobbers=["rsp"], **BEFORE),
    "the way out of a loop, with another number": counting("count_down_again", BOTH_LEAVE, "(= L.rcx #x0000000000000001)"),
    "two ways that go together once": counting("count_down_late", "(= L.edx (bvsub R.edx #x00000001))", "false"),
    "a flag that is known on one side": pair(
        "add_the_carry", "add_the_carry", {"nothing was added": "(= R.rcx C)"}, **CARRY, assume={"no carry": "(= L.cf #b0)", "one there": "(= R.cf #b1)"}
    ),
    "a part of a register that is not the same at entry": pair(
        "move_it",
        "thrice",
        {"three to one": "(= (bvmul #x0000000000000003 L.rax) R.rax)"},
        places=[{}, {}],
        inputs={},
        assume={"the lower halves are equal": "(= L.edi R.edi)"},
        profile="historical",
    ),
}


@functools.cache
def outcome(name):
    data = PROVED.get(name) or DIFFER[name]
    return run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted", "unicorn", "native"))


@pytest.mark.parametrize("name", PROVED)
def test_related_at_the_end(name):
    assert outcome(name).verdict == EQUIVALENT, outcome(name).reason


@pytest.mark.parametrize("name", DIFFER)
def test_a_condition_that_does_not_hold(name):
    found = outcome(name)
    assert found.verdict == DIFFERENT, found.reason
    example = found.counterexample
    assert not example.doubt and example.mismatch.what.startswith("condition: ")
    assert "does not hold at the end" in str(example.mismatch)
    assert {r.side for r in example.replays if r.result == AGREES and r.engine != "lifted"} == {"left", "right"}


def test_the_claim_and_the_reason_name_the_condition(tmp_path):
    """Whoever reads the evidence sees what was proved, and not only that some two functions are alike."""
    found = outcome("one pass through two loops")
    bundle.write(found, from_mapping(PROVED["one pass through two loops"], ROOT), tmp_path / "proof")
    result = json.loads((tmp_path / "proof" / "result.json").read_text())
    first = result["claims"][0]
    assert first["status"] == "proved" and first["claim"].endswith("these conditions hold at the end: the pointer follows the index; the sums are equal")
    assert {"contract: the pointer follows the index", "contract: the sums are equal"} <= {*result["assumptions"]}
    states = json.loads((tmp_path / "proof" / "invariants.json").read_text())
    assert [fact["text"] for fact in states["at exit"] if fact["kind"] == "condition"] == [f"contract: {text}" for text in AT_THE_HEAD]
    assert "is wrong for one number" not in found.reason
    wrong = outcome("wrong for one number, x86-64")
    assert wrong.reason == "with X = 7, the condition 'three of these are two of those' does not hold at the end"


@pytest.mark.parametrize("name", ["a loop, x86-64 and AArch64", "one pass through two loops", "a value on the private stack"])
def test_the_evidence_starts_from_the_conditions(name, tmp_path):
    """A second look at saved evidence builds every question again. So nobody can put a weaker condition into the case file."""
    bundle.write(outcome(name), from_mapping(PROVED[name], ROOT), tmp_path / "proof")
    report = recheck(tmp_path / "proof", find_bitwuzla(), jobs=3, lifter=relift)
    assert report.verdict == EQUIVALENT and not report.problems and report.reproduced == report.queries
    assert len(set(report.tally["equivalence"].values())) == 1  # every question of the claim was discharged

    def weaker(data):
        data["contract"]["ensure"] = {text: "true" for text in data["contract"]["ensure"]}

    def none(data):
        del data["contract"]["ensure"]

    for change in (weaker, none):
        report = recheck(altered(tmp_path / "proof", tmp_path / change.__name__, ("case.json", change)), find_bitwuzla(), jobs=3, lifter=relift)
        assert not report.accepted
        assert any("belongs to no rule" in problem or "the contract has no output" in problem for problem in report.problems), report.problems


@pytest.mark.parametrize("name", ["wrong for one number, x86-64 and AArch64", "another value on the private stack", "another word"])
def test_a_saved_counterexample_runs_again(name, tmp_path):
    bundle.write(outcome(name), from_mapping(DIFFER[name], ROOT), tmp_path / "refutation")
    again = rerun(bundle.read(tmp_path / "refutation"), ("lifted", "unicorn", "native"))
    assert not again.problems and not again.doubt


@pytest.mark.parametrize(
    ("name", "side", "place", "engines"),
    [
        ("another value on the private stack", "left", "changed on the stack", ("lifted", "unicorn", "native")),
        ("another value on the private stack", "right", "rax at the end", ("lifted", "unicorn", "native")),
        ("wrong for one number, x86-64", "right", "rax at the end", ("lifted", "unicorn", "native")),
        ("a flag and the other byte", "left", "flags at the end", ("lifted", "unicorn", "native")),
        ("another word", "right", "other bytes", ("lifted", "unicorn")),  # at an address that no process can have
        ("another word where only the condition looks", "right", "hidden", ("lifted", "unicorn", "native")),
    ],
)
def test_the_evidence_has_whatever_a_condition_is_about(name, side, place, engines, tmp_path):
    """Each engine left on record what it saw there. If one of these rows says something else, it does not go together with the others."""
    bundle.write(outcome(name), from_mapping(DIFFER[name], ROOT), tmp_path / "refutation")
    saved = json.loads((tmp_path / "refutation" / "counterexample.json").read_text())
    rows = {row["engine"]: row for row in saved["replayed on"] if row["side"] == side and row["result"] == AGREES}
    assert rows.keys() == set(engines) and all(row["output"] == saved[side]["output"] for row in rows.values())
    assert saved[side]["output"][place] and not recheck(tmp_path / "refutation", find_bitwuzla(), jobs=3, lifter=relift).problems

    def another(data):
        [output] = [row["output"] for row in data["replayed on"] if (row["engine"], row["side"]) == (engines[-1], side)]
        if isinstance(output[place], dict):
            first = next(iter(output[place]))
            output[place][first] = f"{int(output[place][first][:2], 16) ^ 1:02x}{output[place][first][2:]}"
        else:  # the last digit
            output[place] = f"{output[place][:-1]}{int(output[place][-1], 16) ^ 1:x}"

    report = recheck(altered(tmp_path / "refutation", tmp_path / "other", ("counterexample.json", another)), find_bitwuzla(), jobs=3, lifter=relift)
    assert any(f"the record of {engines[-1]} about the {side} function says that it agrees, but" in problem for problem in report.problems), report.problems


def test_a_difference_at_an_address_that_no_process_has():
    """Nothing says where these functions read, and a random number is no good address. Then the solver finds the same difference at a better one."""
    data = pair("pass_by_index", "pass_by_pointer", {"the sums are equal": "(= L.eax R.eax)"}, inputs={}, places=[{}, {}], memory="ignored", **BEFORE)
    found = run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted", "unicorn", "native"))
    assert found.verdict == DIFFERENT, found.reason
    sample = found.counterexample.pair.sample
    assert sample.id.startswith("elsewhere") and any(p.sample is sample for p in found.pairs)
    first, second = (sample.registers["L.rdi"] + 4 * sample.registers["L.rcx"]) % 2**64, sample.registers["R.rdi"]
    assert 0x10000 <= first < 1 << 45 and 0x10000 <= second < 1 << 45
    # Without other engines there is nothing to look for.
    alone = run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted",))
    assert alone.verdict == UNDECIDED and not any(p.sample.id.startswith("elsewhere") for p in alone.pairs)


def reading(data):
    with pytest.raises(CaseError) as refused:
        from_mapping(data, ROOT)
    return str(refused.value)


@pytest.mark.parametrize(
    ("condition", "more", "words"),
    [
        ("(= L.rax R.nothing)", {}, "nothing"),
        ("(= L.cc_dep1 R.cc_dep1)", {}, "cc_dep1"),  # how the lifter keeps the flags is nobody's business
        ("(= L.sseround R.sseround)", {}, "sseround"),
        ("(= L.public memory)", {}, "memory"),  # nobody keeps the memory at entry
        ("(= L.stack R.stack)", {"frames": "shared", "profile": "historical"}, "stack"),
        ("(bvadd L.rax R.rax)", {}, "is not a condition"),
        ("(= L.rax R.eax)", {}, "cannot compare 64 with 32"),
        ("(= L.rax", {}, ""),
    ],
)
def test_what_a_condition_cannot_be_about(condition, more, words):
    message = reading(pair("twice", "thrice", {"some name": condition}, **more))
    assert "contract.ensure" in message and re.search(words, message), message


def test_a_condition_that_can_fail_is_something_to_look_at():
    """The two functions leave different results, and nobody compares memory. So the condition is the whole claim, and the solver shows that it could fail."""
    found = outcome("a result that is one and a half times the other, x86-64")
    contract = found.problem.contract
    assert not contract.outputs and not contract.regions and len(contract.ensure) == 1
    [question] = [c for c in found.preliminary if c.obligation.id == "entry-output"]
    assert (question.obligation.expect, question.answer.status) == (SAT, SAT) and "two ends that break a condition" in question.text


@pytest.mark.parametrize("condition", ["true", "(= L.rax L.rax)", "(= X X)"])
def test_a_condition_that_says_nothing_is_no_output(condition):
    message = reading(pair("twice", "thrice", {"all is well": condition}))
    assert "the contract has no output" in message and message.endswith("Its conditions at the end hold whatever the functions do")


SMALL = "(bvult {} #x0000000000000010)"


@pytest.mark.parametrize(
    ("conditions", "more"),
    [
        ({"small or not": f"(or {SMALL.format('L.rax')} (bvule #x0000000000000010 L.rax))"}, {}),
        ({"even or odd": "(= (bvand (bvmul R.rax #x0000000000000002) #x0000000000000001) #x0000000000000000)"}, {}),
        ({"what the contract says already": "(bvult X #x0000000000000011)"}, {"assume": {"a small number": SMALL.format("X")}}),
    ],
    ids=["either way", "for every number", "about the input alone"],
)
def test_a_condition_that_nothing_can_break_proves_nothing(conditions, more):
    """These two functions have nothing to do with each other. Such a condition holds all the same, so it is no claim about them."""
    data = pair("twice", "thrice", conditions, **more)
    found = run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted",))
    assert (found.verdict, found.kind) == (UNDECIDED, "contract") and "something to compare" in found.reason
    [failed] = [c for c in found.preliminary if not c.holds]
    assert (failed.obligation.id, failed.answer.status) == ("entry-output", UNSAT)


def test_one_condition_that_can_fail_is_enough():
    always = f"(or {SMALL.format('L.rax')} (bvule #x0000000000000010 L.rax))"
    data = pair("twice", "thrice", {"small or not": always, "three to two": "(= (bvmul #x0000000000000003 L.rax) (bvmul #x0000000000000002 R.rax))"})
    found = run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted",))
    assert found.verdict == EQUIVALENT, found.reason


def test_a_result_that_is_compared_needs_no_condition_that_can_fail():
    data = pair("twice", "twice", {"all is well": "true"}, returns=64)
    found = run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted",))
    assert found.verdict == EQUIVALENT and "entry-output" not in {c.obligation.id for c in found.preliminary}


def test_older_case_files_have_no_conditions_at_the_end():
    data = pair("twice", "thrice", {"some name": "(= L.rax R.rax)"}, returns=64)
    data["schema"] = 1
    for side in ("left", "right"):
        data[side].pop("results", None)
    data["contract"].pop("regions")
    assert "unknown setting: contract.ensure" in reading(data)


def test_what_a_condition_needs_is_kept():
    """The lifter works out a flag only if somebody asks for it, and the search keeps the bits of a register that count."""
    case = from_mapping(PROVED["a flag and a byte"], ROOT)
    assert (case.left.abi.flags_out, case.right.abi.flags_out) == ({"zf"}, set())
    assert case.contract.asked("L") == {"flags": 1 << 6} and case.contract.asked("R") == {"rax": 0xFF}
    entry = from_mapping(PROVED["a flag that is known at entry"], ROOT)
    assert entry.left.abi.flags_in == entry.right.abi.flags_in == {"cf"}
    halves = from_mapping(PROVED["the lower halves"], ROOT)
    assert halves.contract.asked("L") == halves.contract.asked("R") == {"rax": 0xFFFFFFFF}


def test_the_bounded_mode_knows_no_conditions_at_the_end():
    data = copy.deepcopy(PROVED["a result that is one and a half times the other, x86-64"])
    case = dataclasses.replace(from_mapping(data, ROOT), memory=MemoryPlan("bounded"))
    found = run(case, find_bitwuzla(), jobs=3)
    assert found.verdict == UNDECIDED and "bounded memory mode" in found.reason


def test_an_engine_that_sees_another_stack_is_heard():
    """What is on the private stack at the end counts if a condition asks for it. So the engines have to agree about it."""
    found = outcome("another value on the private stack")
    replays = {(r.engine, r.side): r for r in found.counterexample.replays}
    ours, seen = replays["lifted", "left"].output, replays["unicorn", "left"].output
    assert ours.stack is not None and not ours.stack.differences(seen.stack)
    assert replays["unicorn", "right"].output.stack is None
