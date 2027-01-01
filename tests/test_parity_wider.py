"""Loops with vectors on x86-64 and on AArch64, which the authors' checker cannot compare (E02, E03, E04).

A proof here says something about vectors only if there are some. So these tests also look at the
machine code, at the lifted code, at what runs, and at what the obligations are about.
"""

import re
import tomllib
from itertools import pairwise

import capstone
import pytest
import transfer
import wider

from invexalign import engines, image
from invexalign.machine import PUBLIC, RETURNED, Load, Store
from invexalign.run import run
from invexalign.traces import Sample, observe
from invexalign.verify import DIFFERENT, EQUIVALENT

NAMES = {name: rest for name, *rest in wider.names()}
RIGHT = [name for name, (*_, wrong) in NAMES.items() if not wrong]
WRONG = [name for name in NAMES if name not in RIGHT]
FIRST = [name for name in RIGHT if NAMES[name][2] == "lanes"]
#: Two proofs run here: one of each pairing, one of each function, and one from each build. All eight run for the record.
PROVED = ["dot-words-lanes", "mix-lanes-lanes-again"]
#: How long a sample can be before it only takes time.
LONGEST = 40
LANES = wider.LANES
VECTORS = {wider.X86: r"\bxmm\d+\b", wider.ARM: r"\b[qvds]\d+\b"}


def listing(isa, library, symbol):
    """The instructions of a function, as text."""
    loaded = image.load((wider.BUILT / isa / f"{library}.so").read_bytes())
    found = loaded.symbol(symbol)
    segment = next(s for s in loaded.segments if s.address <= found.address < s.address + len(s.contents))
    kind = (capstone.CS_ARCH_X86, capstone.CS_MODE_64) if isa == wider.X86 else (capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    code = segment.contents[found.address - segment.address :][: found.size]
    return [(i.address, i.mnemonic, i.op_str) for i in capstone.Cs(*kind).disasm(code, found.address)]


@pytest.fixture(scope="module")
def prepared():
    return {name: transfer.prepared(wider.CASES / f"{name}.toml") for name in NAMES}


def sample(problem, count, seed=0):
    """Two arrays of so many words, far away from each other."""
    contents = {
        region.name: bytes((13 * n * n + 7 * n + 31 * place + seed) % 256 for n in range(4 * count)) for place, region in enumerate(problem.contract.regions)
    }
    inputs = {"N": count, "Key": 0x9E3779B9 + seed}
    inputs |= {region.base.param: 0x30000000 + 0x10000000 * place for place, region in enumerate(problem.contract.regions)}
    return Sample("chosen", "chosen", {i.name: inputs[i.name] for i in problem.contract.inputs}, contents, seed="wider", background=0xA5)


# ------------------------------------------------------------------- the cases


def test_the_files_are_what_the_script_writes():
    assert {path.stem for path in wider.CASES.glob("*")} == {*NAMES}
    assert all((wider.CASES / f"{name}.toml").read_text() == wider.case(name) for name in NAMES)


def test_a_case_says_nothing_about_what_comes_out():
    """There are both pairings in two builds, and each has a mistake in one lane on each side that has lanes."""
    assert (len(RIGHT), len(WRONG)) == (8, 12)
    for name in NAMES:
        assert not re.search(r"EQUIVALENT|DIFFERENT|align(ment)?\s*=\s*\"|invariant|ratio", (wider.CASES / f"{name}.toml").read_text())


def test_the_length_can_be_anything():
    """No condition limits it. The contract even has to admit arrays that no test could hold."""
    for name in NAMES:
        contract = tomllib.loads((wider.CASES / f"{name}.toml").read_text())["contract"]
        assert contract["inputs"]["N"] == 64 and "assume" not in contract and contract["separate"] is True
        assert {region["count"] for region in contract["regions"]} == {"N"}
        assert "(= N #x1000000000000000)" in contract["must_admit"].values() and "(= N #x0000000000000000)" in contract["must_admit"].values()


def test_the_tests_have_every_length_that_the_contract_names():
    needed = {0, 1, LANES - 1, LANES, LANES + 1, 2 * LANES - 1, 2 * LANES, 2 * LANES + 1}
    seen = {*wider.TRAINING, *wider.HELD_OUT}
    assert needed <= {*wider.TRAINING} and not seen & {*wider.BLIND}
    # What the search never sees has every remainder, too, and lengths of many vectors.
    assert {n % LANES for n in wider.BLIND} == {n % LANES for n in wider.HELD_OUT} == {*range(LANES)}
    assert max(wider.BLIND) > 3 * max(seen)


# ------------------------------------------------- the vectors in the machine code


@pytest.mark.parametrize("library", ["lanes", "lanes_again"])
@pytest.mark.parametrize("isa", [wider.X86, wider.ARM])
def test_only_the_loops_for_four_words_have_vectors(isa, library):
    lanewise = {
        (wider.X86, "mix"): {"paddd", "pxor"},
        (wider.X86, "dot"): {"pmulld", "paddd"},
        (wider.ARM, "mix"): {"add v", "eor v"},
        (wider.ARM, "dot"): {"mla v"},
    }
    for function in ("mix", "dot"):
        words = listing(isa, library, f"{function}_words")
        assert not any(re.search(VECTORS[isa], operands) for _, _, operands in words)
        lanes = [f"{name} {operands}" for _, name, operands in listing(isa, library, f"{function}_lanes")]
        assert all(any(line.startswith(wanted) for line in lanes) for wanted in lanewise[isa, function]), lanes
        # Whole vectors move between memory and registers.
        assert sum(bool(re.match(r"movdqu|ldr q|str q", line)) for line in lanes) == 2, lanes


def test_the_lifted_loops_move_sixteen_bytes_at_a_time(prepared):
    for name, (function, left, _, _) in NAMES.items():
        _, problem = prepared[name]
        for party, kind in zip(problem.parties, (left, "lanes"), strict=True):
            loads, stores = (
                {e.size for block in party.function.blocks.values() for e in block.events if isinstance(e, sort) and e.region == PUBLIC}
                for sort in (Load, Store)
            )
            assert loads == ({4} if kind == "words" else {4, 16}), name
            assert stores == (set() if function == "dot" else loads), name


# ----------------------------------------------------------------- what runs


@pytest.mark.parametrize("name", RIGHT)
def test_a_run_has_whole_vectors_and_then_single_words(prepared, name):
    """Every length from the plan: as many vectors as fit, then the words that are left, and nothing at all for no words."""
    _, problem = prepared[name]
    arrays = 2 + (NAMES[name][0] == "mix" and -1)
    for count in sorted(n for n in {*wider.TRAINING, *wider.HELD_OUT, *wider.BLIND} if n <= LONGEST):
        pair = observe(problem, sample(problem, count), 4000)
        assert pair.left.status == pair.right.status == RETURNED
        for trace, kind in ((pair.left, NAMES[name][1]), (pair.right, "lanes")):
            sizes = [touch.size for touch in trace.touches if touch.region == PUBLIC and not touch.writes]
            whole = count // LANES if kind == "lanes" else 0
            assert (sizes.count(16), sizes.count(4)) == (arrays * whole, arrays * (count - LANES * whole)), (count, kind)


@pytest.mark.parametrize("name", RIGHT)
def test_independent_engines_agree_and_run_the_vectors(prepared, name):
    """The emulator and a real processor, or QEMU for the other one, get the same results on five words and on none.

    One function has an instruction that the emulator gets wrong, so there the processor is the only judge.
    """
    case, problem = prepared[name]
    replay = engines.replay_on(("unicorn", "native"), (case.left.binary, case.right.binary))
    for count in (0, 5, 11):
        found = replay(problem, sample(problem, count))
        assert {r.result for r in found} <= {engines.AGREES, "skipped"}, found
        assert {r.side for r in found if r.result == engines.AGREES and r.independent} == {"left", "right"}, found
        for r in found:
            if r.result != engines.AGREES or "executed" not in r.record:
                assert r.engine == "native" or "phaddd" in r.detail, r
                continue
            party = problem.parties[r.side == "right"]
            symbol = party.function.symbol
            vectors = [at for at, _, operands in listing(party.abi.isa, NAMES[name][2], symbol) if re.search(r"xmmword ptr|^q\d", operands)]
            ran = [range(*(int(end, 16) + n for n, end in enumerate(part.split("-")))) for part in r.record["executed"]]
            base = party.function.address - image.load(getattr(case, r.side).binary.read_bytes()).symbol(symbol).address
            assert all(any(at + base in part for part in ran) == (count >= LANES) for at in vectors), (r.side, count)


# ----------------------------------------------------------------- the proofs


@pytest.fixture(scope="module")
def verdicts(bitwuzla):
    found = {}

    def verdict(name):
        if name not in found:
            found[name] = run(transfer.load(wider.CASES / f"{name}.toml"), bitwuzla, jobs=3, engines=("lifted", "unicorn", "native"))
        return found[name]

    return verdict


@pytest.mark.parametrize("name", PROVED)
def test_the_proof_goes_through_the_vectors(verdicts, name):
    """One edge of the proof is a round with a vector, against four single words or another vector. Another one is about what is left."""
    outcome = verdicts(name)
    assert outcome.verdict == EQUIVALENT and outcome.attempt.safe and outcome.attempt.terminates
    function, left, *_ = NAMES[name]
    arrays = 1 if function == "mix" else 2

    def loads(edge):
        """How many single words and how many vectors each side reads on an edge."""
        found = []
        for party, path in zip(outcome.problem.parties, (edge.left, edge.right), strict=True):
            sizes = [e.size for place in path[:-1] for e in party.function.blocks[place].events if isinstance(e, Load) and e.region == PUBLIC]
            found.append((sizes.count(4) // arrays, sizes.count(16) // arrays))
        return tuple(found)

    graph = outcome.attempt.graph
    round_ = ((LANES, 0) if left == "words" else (0, 1), (0, 1))
    kinds = {graph.edge_name(edge): loads(edge) for edge in graph.edges}
    assert round_ in kinds.values() and ((1, 0), (1, 0)) in kinds.values(), kinds
    # Such a round starts and ends at the same place, so it stands for any number of them.
    around = [edge for edge in graph.edges if loads(edge) == round_ and edge.source == edge.target]
    assert around
    held = [c.obligation for c in outcome.attempt.checked if c.holds and c.obligation.refs.get("edge") == graph.edge_name(around[0])]
    assert {"preservation"} <= {obligation.kind for obligation in held}, {obligation.kind for obligation in held}


@pytest.mark.parametrize("name", WRONG)
def test_a_mistake_in_one_lane_is_found_and_confirmed(prepared, verdicts, name):
    """It takes four words to see it. The emulator and this processor, or QEMU, see the same wrong lane."""
    outcome = verdicts(name)
    assert outcome.verdict == DIFFERENT and outcome.counterexample.pair.sample.inputs["N"] >= LANES
    independent = {(r.side, r.engine): r.result for r in outcome.counterexample.replays if r.independent}
    assert {side for (side, _), result in independent.items() if result == engines.AGREES} == {"left", "right"}, independent
    # Three words are no vector, so there both versions are right.
    case, problem = prepared[name]
    replay = engines.replay_on(("native",), (case.left.binary, case.right.binary))
    few = replay(problem, sample(problem, LANES - 1))
    if any(r.output is None for r in few):
        pytest.skip(next(r.detail for r in few if r.output is None))
    assert few[0].output == few[1].output
    left, right = replay(problem, sample(problem, 11))
    if NAMES[name][0] == "dot":
        assert left.output.values != right.output.values
    else:
        to = problem.contract.regions[0]
        start = sample(problem, 11).inputs[to.base.param]
        wrong = {
            (at - start) // 4 for at in left.output.changed.keys() | right.output.changed.keys() if left.output.changed.get(at) != right.output.changed.get(at)
        }
        assert wrong == {2, 6}


# ------------------------------------------------------------- the second build


def shape(isa, library, symbol):
    """The blocks in the order of their addresses: the branch at the end of each, and which block it leads to."""
    code = listing(isa, library, symbol)
    jumps = {at: int(operands.rpartition(" ")[2].strip("#"), 16) for at, name, operands in code if re.match(r"j\w+$|b$|b\.|cbn?z$|tbn?z$", name)}
    after = [following for (at, *_), (following, *_) in pairwise(code) if at in jumps]
    starts = sorted({code[0][0], *jumps.values(), *after})
    places = {start: number for number, start in enumerate(starts)}
    return [(places[max(s for s in starts if s <= at)], places[target]) for at, target in sorted(jumps.items())]


@pytest.mark.parametrize(
    ("isa", "symbol"), [(wider.X86, "mix_words"), (wider.X86, "dot_words"), *((isa, f"{f}_lanes") for isa in VECTORS for f in ("mix", "dot"))]
)
def test_the_second_build_has_other_registers_and_other_branches(isa, symbol):
    """The first build tests at the end of a loop, and the second one at its start."""
    first, second = (listing(isa, library, symbol) for library in ("lanes", "lanes_again"))
    assert shape(isa, "lanes", symbol) != shape(isa, "lanes_again", symbol)
    # Nor is it the same code with some blocks moved: even the lines that do the work name other registers.
    lines = [{f"{name} {operands}" for _, name, operands in code if not name.startswith(("j", "b", "ret", "nop"))} for code in (first, second)]
    assert lines[0] - lines[1] and lines[1] - lines[0]
    registers = [
        re.findall(r"\b(?:[re][a-ds][xpi]|[re][sd]i|r\d+d?|xmm\d+|[wxqv]\d+)\b", " ".join(operands for _, _, operands in code)) for code in (first, second)
    ]
    order = [list(dict.fromkeys(re.sub(r"^[qv](?=\d)", "v", name) for name in found)) for found in registers]
    assert order[0] != order[1]


def test_both_builds_come_from_one_source():
    import build

    source, *flags = build.LIBRARIES["lanes_again"]
    assert build.LIBRARIES["lanes"] == [source] and "-regalloc=basic" in flags
