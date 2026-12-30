"""Section 4.3: what is easy to get wrong about each comparison.

Every trap is looked at in three places: in the record that both tools get their commands from, in the contract
of the case file, and in runs of the two programs. The runs are those of the lifted code, which the tests of
test_memory.py, test_parity_s000.py and test_instructions.py hold against other engines.
"""

import dataclasses
import functools
import json
import random
import re

import contracts
import pytest
import transfer
from building import ROOT

from invexalign.machine import PUBLIC, STACK
from invexalign.terms import and_, evaluate
from invexalign.traces import Noise, Sample, compare, observe, output_of

TSVC = [name for name in contracts.names() if contracts.family(name) == "tsvc"]
#: The arrays that the kernels work on, in bytes.
ARRAYS = {"a": 512, "b": 512, "c": 512, "d": 512, "e": 512, "aa": 1024}
RESULT = "return value"
#: What test_parity.py holds against the files.
MANIFEST = json.loads((ROOT / "parity" / "manifest.json").read_text())["cases"]


@functools.cache
def loaded(name):
    return transfer.prepared(ROOT / "parity" / "cases" / f"{name}.toml")


def ran(name, inputs, problem=None, **memory):
    """The runs of both functions, or None if the contract does not allow the input."""
    problem = problem or loaded(name)[1]
    values = {i.name: 0 for i in problem.contract.inputs} | inputs
    return observe(problem, Sample("trap", "test", values, **memory), 10_000)


def outputs(name, pair, problem=None):
    parties = (problem or loaded(name)[1]).parties
    return [output_of(problem or loaded(name)[1], party, trace) for party, trace in zip(parties, (pair.left, pair.right), strict=True)]


def allows(name, **inputs):
    """Whether the assumptions of a contract hold, without a run. The memory of the largest inputs would not fit into this machine."""
    return bool(evaluate(and_(*(term for _, term in loaded(name)[1].contract.assume)), inputs))


def vectors(name):
    """For each side, the names of the instructions that use a vector register, and how many of them compute several numbers at once."""
    sides = MANIFEST[name]["left"], MANIFEST[name]["right"]
    return [({form.split()[0] for form in side["vector instructions"]}, side["on several numbers at once"]) for side in sides]


# ------------------------------------------------------------- paper_example


def test_paper_example_keeps_the_two_bounds_of_the_authors():
    record, contract = contracts.contract("paper_example"), loaded("paper_example")[1].contract
    assert (record.left.function, record.right.function) == ("bitflip", "bitflip_vec") and record.left.image == record.right.image
    assert record.assume == "t_%rsi<268435455&t_%rdi<1152921504606846975"
    assert not contract.outputs and contract.compares_memory  # no register is compared, and all of memory is
    assert allows("paper_example", Rdi=1152921504606846974, Rsi=268435454) and allows("paper_example", Rdi=0, Rsi=0)
    assert not allows("paper_example", Rdi=0, Rsi=268435455) and not allows("paper_example", Rdi=1152921504606846975, Rsi=0)
    # The bounds are about 64 bits. A number whose lower half is small is not a small number.
    assert not allows("paper_example", Rdi=0, Rsi=1 << 32)


@pytest.mark.parametrize("start", (0x601038, 0x601040, 0x50000003))
def test_paper_example_may_start_anywhere(start):
    """Also inside the image of the program and at an odd address. Our own contract for these functions rules out both."""
    for length in (0, 1, 2, 5):
        text = bytes(random.Random(f"{start} {length}").randbytes(4 * length))
        pair = ran("paper_example", {"Rdi": start, "Rsi": length}, contents={"array": text})
        left, right = outputs("paper_example", pair)
        assert left == right and left.changed == {start + n: byte ^ 0xFF for n, byte in enumerate(text)}


def test_paper_example_is_no_vector_code():
    assert vectors("paper_example") == [(set(), 0), (set(), 0)]
    pair = ran("paper_example", {"Rdi": 0x50000000, "Rsi": 6}, contents={"array": bytes(24)})
    widths = [{touch.size for touch in trace.touches if touch.writes and touch.region == PUBLIC} for trace in (pair.left, pair.right)]
    assert widths == [{4}, {8}]  # what it calls a vector is one word of 64 bits in a general register


# ---------------------------------------------------------------------- TSVC


@pytest.mark.parametrize("name", TSVC)
def test_a_count_is_an_unsigned_number_up_to_15(name):
    assert contracts.contract(name).assume == "(t_%rdi<=15)"
    assert all(compare(loaded(name)[1], ran(name, {"Rdi": count})) is None for count in (0, 1, 15))
    # A small lower half does not make a count small, and neither does a sign.
    assert not any(ran(name, {"Rdi": count}) for count in (16, 1 << 32, 1 << 63, (1 << 64) - 1))


def test_the_number_of_tests_is_no_part_of_the_claim():
    """Their runs of s176 start from 128 tests, and those of s000 from 256. What they claim about the two is the same."""
    assert [contracts.search(name).tests for name in ("s176-gcc", "s000-gcc")] == ["TSVC/testcases/128", "TSVC/testcases/256"]
    one, other = (contracts.contract(name).to_json() for name in ("s176-gcc", "s000-gcc"))
    assert {key for key in one if one[key] != other[key]} == {"id", "left", "right", "signature", "rodata"}


# ------------------------------------------------------------ sum1d and vdotr


def filled(seed):
    draw = random.Random(seed)
    return {name: draw.randbytes(size) for name, size in ARRAYS.items()}


def test_sum1d_compares_its_sum_and_vdotr_does_not():
    for compiler in ("gcc", "llvm"):
        assert "rax" in contracts.contract(f"sum1d-{compiler}").exit and "rax" not in contracts.contract(f"vdotr-{compiler}").exit
        assert [o.name for o in loaded(f"sum1d-{compiler}")[1].contract.outputs] == [RESULT]
        assert not loaded(f"vdotr-{compiler}")[1].contract.outputs


@pytest.mark.parametrize("compiler", ("gcc", "llvm"))
def test_the_sum_of_vdotr_has_a_comparison_of_its_own(compiler):
    """The mutant changes the sum and nothing else. The authors' claim does not notice it, and the comparison of the sum does."""
    plain, summed, wrong = (f"vdotr-{compiler}{more}" for more in ("", "-sum", "-wrong-sum"))
    assert contracts.contract(plain).assume == contracts.contract(summed).assume and [contracts.expected(n) for n in (summed, wrong)] == [
        "EQUIVALENT",
        "DIFFERENT",
    ]
    case, _ = loaded(plain)
    blind = dataclasses.replace(case, right=loaded(wrong)[0].right).problem(*(p.function for p in loaded(wrong)[1].parties))
    noticed = 0
    for count in range(1, 16):
        inputs, memory = {"Rdi": count}, {"contents": filled(count)}
        (one, other), (_, changed) = outputs(summed, ran(summed, inputs, **memory)), outputs(wrong, ran(wrong, inputs, **memory))
        assert one == other and not one.changed and not changed.changed  # neither function writes anything
        noticed += changed.values != one.values
        assert compare(blind, ran(plain, inputs, blind, **memory)) is None
    assert noticed == 15


def test_both_sums_have_run_for_the_record():
    settled = {row["comparison"]: row["verdict"] for path in (ROOT / "parity" / "attempts" / "candidate").glob("*.json") for row in rows(path)}
    for compiler in ("gcc", "llvm"):
        assert (settled[f"vdotr-{compiler}-sum"], settled[f"vdotr-{compiler}-wrong-sum"]) == ("EQUIVALENT", "DIFFERENT")


def rows(ledger):
    return [row for row in json.loads(ledger.read_text())["attempts"] if row["state"] == "finished"]


# ---------------------------------------------------- s127, s452 and the paper


def test_the_label_of_the_paper_stays_next_to_what_the_code_does():
    """Figure 10 counts these two among the vectorized functions. One has no vector register, and the other uses them for single numbers."""
    notes = json.loads((ROOT / "parity" / "paper.json").read_text())["notes"]
    assert notes.keys() == {"s127-llvm", "s452-llvm"}
    assert "no vector instruction" in notes["s127-llvm"] and vectors("s127-llvm") == [(set(), 0), (set(), 0)]
    assert "one number at a time" in notes["s452-llvm"] and [several for _, several in vectors("s452-llvm")] == [0, 0]
    for name, case in MANIFEST.items():
        if name in TSVC:  # of all others, the paper says what the code shows
            assert case["paper"]["vectorized"] == (case["right"]["on several numbers at once"] > 0) or name in notes
    for name in notes:
        assert MANIFEST[name]["paper"]["vectorized"] is True and MANIFEST[name]["required"] and MANIFEST[name]["gates"] == ["C"]


@pytest.mark.parametrize("name", ("s452-gcc", "s452-llvm"))
def test_s452_still_computes_with_floating_point_numbers(name):
    (left, _), (right, several) = vectors(name)
    assert {"cvtsi2ss", "mulss", "addss", "cvttss2si"} <= left
    assert ({"cvtdq2ps", "mulps", "addps", "cvttps2dq"} <= right and several) if name.endswith("gcc") else ({"mulss", "addss"} <= right and not several)
    assert MANIFEST[name]["required"] and MANIFEST[name]["gates"] == ["C"]
    # a[i] = b[i] + c[i] * (float) (i+1). These numbers are small enough for a float to be exact.
    b, c = range(3, 131), range(-60, 68)
    contents = {**filled(name), "b": words(b), "c": words(c)}
    one, other = outputs(name, ran(name, {"Rdi": 15}, contents=contents))
    expected = words([b[i] + c[i] * (i + 1) for i in range(120)]) + contents["a"][480:]
    assert one == other and bytes(one.changed.get(0x601080 + n, contents["a"][n]) for n in range(512)) == expected


#: Section 7.3 has the first three groups. Each row says which names come in, and how many pairs then have no others.
GROUPS = [
    ({"movdqa", "paddd", "movaps"}, 9, 19),
    ({"pmulld"}, 13, 30),
    ({"movdqu", "movups", "pshufd"}, 17, 42),
    ({"movd"}, 17, 47),
    ({"pcmpeqd", "punpckhdq", "punpckldq"}, 17, 50),
    ({"pxor", "psrldq", "phaddd", "movhlps"}, 17, 54),
    ({"cvtsi2ss", "mulss", "addss", "cvttss2si", "xorps", "cvtdq2ps", "mulps", "addps", "cvttps2dq"}, 17, 56),
]


def test_the_groups_of_vector_instructions():
    """In the 17 public pairs of TSVC, and in all 56. The names come from the bytes of the pinned images, and test_parity.py works them out again."""
    known, public = set(), json.loads((ROOT / "parity" / "benchmarks.json").read_text())["public"]
    page = (ROOT / "parity" / "README.md").read_text()
    for names, of_public, of_all in GROUPS:
        known |= names
        covered = [name for name in TSVC if all(here <= known for here, _ in vectors(name))]
        assert (len(set(public) & set(covered)), len(covered)) == (of_public, of_all)
        row = next(line for line in page.splitlines() if line.startswith("| `") and set(re.findall("`([a-z0-9]+)`", line)) == names)
        assert [cell.strip() for cell in row.split("|")[-3:-1]] == [str(of_public), str(of_all)]
    assert len(public) == 17 and len(TSVC) == 56


def words(numbers):
    return b"".join((number % 2**32).to_bytes(4, "little") for number in numbers)


# --------------------------------------------------------------------- strlen


def test_strlen_has_no_condition_and_names_no_memory():
    record, contract = contracts.contract("strlen"), loaded("strlen")[1].contract
    assert (record.left.function, record.right.function, record.entry, record.exit) == ("func_2", "func_1", ("rdi",), ("rax",))
    assert record.assume == "" and not contract.assume and not contract.regions
    assert [i.name for i in contract.inputs] == ["Rdi"] and [o.name for o in contract.outputs] == [RESULT] and contract.outputs[0].bits == 64


@pytest.mark.parametrize("length", (0, 1, 6, 7, 8, 9, 23))
@pytest.mark.parametrize("start", range(8))
def test_a_string_ends_at_its_first_zero_whatever_comes_after(start, length):
    address = 0x50000000 + start
    text = {address + n: 1 + (37 * n + start) % 255 for n in range(length)} | {address + length: 0}
    for after in (0x00, 0x01, 0x80, 0xFF, Noise(100 * start + length)):
        pair = ran("strlen", {"Rdi": address}, cells={PUBLIC: text}, background=after)
        left, right = outputs("strlen", pair)
        assert left == right and left.values == {RESULT: length} and not left.changed


def test_the_fast_version_reads_beyond_the_end_and_the_claim_allows_it():
    """It reads whole words. So it can touch up to seven bytes after the terminator, and the slow one touches none."""
    pair = ran("strlen", {"Rdi": 0x50000000}, cells={PUBLIC: {0x50000000: 0}}, background=0xFF)
    furthest = [max(touch.address + touch.size for touch in trace.touches if touch.region == PUBLIC) for trace in (pair.left, pair.right)]
    assert furthest == [0x50000001, 0x50000008] and compare(loaded("strlen")[1], pair) is None


# -------------------------------------------------------------------- aplas17


def test_aplas17_has_the_condition_the_array_and_the_exit_of_the_authors():
    record, (case, problem) = contracts.contract("aplas17"), loaded("aplas17")
    assert [(p.image, p.function) for p in (record.left, record.right)] == [("aplas17-gcc-O0", "sum_positive"), ("aplas17-gcc-O1", "sum_positive")]
    assert (record.entry, record.exit, record.assume) == (("rdi", "rsp", "rbp"), ("rsp", "rbp"), "t_%rdi<145&t_%rsp>16777216")
    assert {r.name: (r.place.start, len(r.place)) for r in problem.contract.regions} == {"g": (0x6010C0, 576), "sum": (0x601080, 4)}
    assert problem.contract.compares_memory and not problem.contract.outputs and case.left.symbol == case.right.symbol
    assert ran("aplas17", {"Rdi": 144}) and not any(ran("aplas17", {"Rdi": n}) for n in (145, 1 << 32, (1 << 64) - 1))


@pytest.mark.parametrize("start", (0, 1, 0x7FFFFFFF, 0xDEADBEEF))
def test_aplas17_adds_to_any_sum_and_one_version_stores_it_at_the_end(start):
    for count in (0, 1, 2, 17, 143, 144):
        numbers = [random.Random(f"{start} {count} {n}").randrange(-(2**31), 2**31) for n in range(144)]
        pair = ran("aplas17", {"Rdi": count}, contents={"g": words(numbers), "sum": words([start])})
        left, right = outputs("aplas17", pair)
        found = (start + sum(n for n in numbers[:count] if n > 0)) % 2**32
        assert left == right and words([found]) == bytes(left.changed.get(0x601080 + n, words([start])[n]) for n in range(4))
        # The left one stores the sum in every round that adds something, and the right one after the last round.
        stores = [[t for t in trace.touches if t.writes and t.region == PUBLIC] for trace in (pair.left, pair.right)]
        assert len(stores[0]) == sum(n > 0 for n in numbers[:count]) and len(stores[1]) == (count > 0)
        assert all((t.address, t.size) == (0x601080, 4) for side in stores for t in side)
        # The left one keeps its variables on the stack, and the right one in registers.
        assert [any(t.region == STACK and t.writes for t in trace.touches) for trace in (pair.left, pair.right)] == [True, False]
