"""V01 to V06: the first kernel of the paper, from two programs to evidence that others can check.

The judge is ``kernel`` below, written from the C source and a review of the machine code. It
shares nothing with the verifier, and the verifier never sees it. The runs that count for the
record are made by ``make parity-case``. These tests repeat them.
"""

import dataclasses
import hashlib
import json
import random
import re
import shutil
import subprocess
import sys
import tomllib
from collections import Counter

import candidate
import checker
import contracts
import judge
import manifest
import pytest
import rebuild
import series
import transfer

import cases
from invexalign import bundle, engines, image
from invexalign.cli import main
from invexalign.decoding import decode
from invexalign.graph import graph_checks, make_graph
from invexalign.machine import PUBLIC, Check, Load, Store
from invexalign.recheck import recheck
from invexalign.rules import Rules
from invexalign.run import run
from invexalign.traces import Sample

CASE, MUTANT = "s000-gcc", "s000-gcc-wrong-lane"
FROZEN = series.now(series.TRIAL)
O1 = "0e1c7c388405d08afbcbf7faf26b505bceda4d02695967d22ca39f8f7e73dac4"
O3 = "c85d9aa7fbeb4b1ce547aea26cdb4e88bd9aa56f3bcaeb5cafb875ebfb3da6cf"
#: Where the linker script puts two arrays of 128 words and the four ones, as the review found them.
A, B, WORDS, ONES = 0x601080, 0x601280, 128, 0x601A80
#: The lane that the mutant leaves alone, counted from the lowest address.
LANE = 3
PACKED = ("movdqa", "paddd", "movaps")


def kernel(count, a, b, wrong=None):
    """for (i = 0; i < 8 * count; i++) a[i] = b[i] + 1, except that one lane may forget the one."""
    return [(b[i] + (i % 4 != wrong)) % 2**32 if i < 8 * count else a[i] for i in range(WORDS)]


PATTERNS = {
    "distinct": lambda place: [(place + n + 1) * 0x01030507 % 2**32 for n in range(WORDS)],
    "zeros": lambda place: [0] * WORDS,
    "all ones": lambda place: [0xFFFFFFFF] * WORDS,
    "signed boundaries": lambda place: [0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 0x7FFFFFFE, 0x80000001] * (WORDS // 5) + [0x7FFFFFFF] * (WORDS % 5),
    "alternating": lambda place: [0x55555555, 0xAAAAAAAA] * (WORDS // 2),
    "random 1": lambda place: random.Random(place + 1).choices(range(2**32), k=WORDS),
    "random 2": lambda place: random.Random(place + 2).choices(range(2**32), k=WORDS),
}
COUNTS = (0, 1, 15)


def raw(words):
    return b"".join(word.to_bytes(4, "little") for word in words)


@pytest.fixture(scope="module")
def prepared():
    """Case and problem of the original and of the mutant."""
    return {name: transfer.prepared(cases.CASES / f"{name}.toml") for name in (CASE, MUTANT)}


def runs(prepared, name, count, a, b, wanted=("unicorn", "native")):
    """What both programs do on independent engines, by side and engine."""
    case, problem = prepared[name]
    inputs = {i.name: 0x1111111111111111 * n for n, i in enumerate(problem.contract.inputs, 5)} | {"Rdi": count}
    sample = Sample("chosen", "chosen", inputs, {"a": raw(a), "b": raw(b)}, seed="v01", background=0xA5)
    return {(r.side, r.engine): r for r in engines.replay_on(wanted, (case.left.binary, case.right.binary))(problem, sample)}


def executed(replay):
    """The names of all instructions that ran."""
    found = set()
    for stretch in replay.record["executed"]:
        first, last = (int(end, 16) for end in stretch.split("-"))
        path = {hashlib.sha256(p.read_bytes()).hexdigest(): p for p in PROGRAMS}[replay.record["program"]]
        segment = next(s for s in image.load(path.read_bytes()).segments if s.address <= first < s.address + s.size)
        found |= {i.name for i in decode(segment.contents[first - segment.address : last + 1 - segment.address], first)}
    return found


PROGRAMS = [manifest.HERE / "binaries" / name for name in ("tsvc-gcc-O1", "tsvc-gcc-O3", f"mutants/{MUTANT}")]


# ------------------------------------------------------------------ V01, valid


def test_v01_both_programs_and_the_authors_command_are_the_pinned_ones(prepared):
    case, _ = prepared[CASE]
    assert (case.left.sha256, case.right.sha256) == (O1, O3)
    assert [hashlib.sha256(side.binary.read_bytes()).hexdigest() for side in (case.left, case.right)] == [O1, O3]
    assert (case.left.symbol, case.right.symbol) == ("s000", "s000")
    registers = "{ %rax %rbx %rcx %rdx %rsi %rdi %rsp %rbp %r8 %r9 %r10 %r11 %r12 %r13 %r14 %r15 }"
    command = contracts.settings(contracts.reference_command(CASE))
    assert (command["--target"], command["--rewrite"], command["--rodata"]) == ("baseline/s000.s", "gcc/s000.s", "rodata")
    assert (command["--assume"], command["--strategy"], command["--heap_out"]) == ("(t_%rdi<=15)", "ddec", True)
    assert command["--live_out"] == frozenset("%rbx %rsp %rbp %r12 %r13 %r14 %r15".split())
    assert command["--def_in"] <= frozenset([*registers.strip("{} ").split(), *(f"%xmm{n}" for n in range(16))])
    # What their checker read is recorded with its hash, and is what the import laid out.
    assert checker.digests(CASE).keys() == {"baseline/s000.s", "gcc/s000.s", "testcases/256", "rodata"}


def test_v01_the_code_is_what_the_authors_proved(prepared):
    for role, size in (("target", 0x39), ("rewrite", None)):
        side = manifest._side(CASE, role)
        for found in (side["archived run"], side["archived run"]["in the archived layout"], side["reference input"]):
            assert "problem" not in found and found["bytes"] == side["size"]
        assert size is None or side["size"] <= 2 * size


def test_v01_our_theorem_implies_theirs(bitwuzla):
    found = transfer.examine(CASE, bitwuzla)
    assert transfer.reasons(found) == []


def test_v01_the_packed_loop_is_lifted_with_its_real_memory_operations(prepared):
    _, problem = prepared[CASE]
    left, right = (p.function for p in problem.parties)
    accesses = [[e for block in f.blocks.values() for e in block.events] for f in (left, right)]
    in_public = [[(type(e), e.size) for e in events if isinstance(e, Load | Store) and e.region == PUBLIC] for events in accesses]
    assert in_public == [[(Load, 4), (Store, 4)], [(Load, 16), (Store, 16)]]
    assert [e.fault for e in accesses[1] if isinstance(e, Check)] == ["a 16-byte access has to be aligned"] * 2
    assert dict(right.constants) == {ONES: (1).to_bytes(4, "little") * 4}


@pytest.mark.parametrize("pattern", PATTERNS)
@pytest.mark.parametrize("count", COUNTS)
def test_v01_both_programs_do_what_the_source_says(prepared, count, pattern):
    a, b = PATTERNS[pattern](1000), PATTERNS[pattern](5000)
    before, after = raw(a), raw(kernel(count, a, b))
    changed = {A + n: byte for n, byte in enumerate(after) if byte != before[n]}
    for (side, engine), replay in runs(prepared, CASE, count, a, b).items():
        assert replay.result == "agrees", (side, engine, replay.detail)
        # Nothing else changes: not the rest of a, nor b, nor any other byte.
        assert replay.output.changed == changed
        if engine != "unicorn":
            continue
        assert replay.record["written"] == ([f"{A:#x}-{A + 32 * count - 1:#x}"] if count else [])
        assert bool(executed(replay) & {"paddd"}) == (side == "right" and count > 0)
        if side == "right" and count:
            assert executed(replay) >= {*PACKED}


def test_v01_at_most_120_of_128_words_are_written():
    assert 8 * max(COUNTS) == 120
    a, b = PATTERNS["distinct"](0), PATTERNS["random 1"](0)
    assert kernel(15, a, b)[120:] == a[120:] and kernel(0, a, b) == a


# ---------------------------------------------------------- V02, V04, one attempt


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    return tmp_path_factory.mktemp("candidate")


@pytest.fixture(scope="module")
def proof(work):
    return candidate.attempt(CASE, "standard", FROZEN, candidate.Places(work=work))


@pytest.fixture(scope="module")
def difference(work):
    return candidate.attempt(MUTANT, "standard", FROZEN, candidate.Places(work=work))


def judged(folder):
    return candidate.judged(folder, FROZEN, candidate.Places(work=folder.parents[1]))


def reports(folder):
    """What the two fresh checks of an attempt said, with their logs."""
    store = folder.parents[1] / "checks" / folder.name
    check = store / judged(folder)["check"]
    said = json.loads((check / "check.json").read_text())["checks"]
    return {name: (said[name], (check / f"{name}.log").read_text()) for name in judge.CHECKS}


def data(folder, name):
    return json.loads((folder / "bundle" / name).read_text())


def test_v02_the_equivalence_is_proved_by_the_command_line_tool(proof):
    found = judged(proof)
    assert (found["state"], found["verdict"], found["assistance"]) == ("finished", "EQUIVALENT", "automatic")
    assert found["claims"] == ["equivalence", "safety", "termination"]
    index = data(proof, "obligations/index.json")
    assert len(index["obligations"]) == found["obligations"] > 50
    assert all(entry["actual"] == entry["expected"] for entry in index["obligations"])


def test_v02_the_case_file_holds_the_whole_domain_and_no_hint(proof):
    case = data(proof, "case.json")
    assert case.keys() == {"schema", "name", "title", "left", "right", "contract", "tests"}
    assert case["contract"]["assume"] == {"count is at most 15": "(bvule Rdi #x000000000000000f)"}
    assert case["contract"]["profile"] == "historical"
    assert case["tests"].keys() == {"states", "samples", "values"}


def test_v02_the_proof_is_an_induction_and_no_enumeration(proof):
    alignment = data(proof, "alignment.json")
    loops = [edge for edge in alignment["edges"] if edge["from"] == edge["to"]]
    assert loops
    scalar, packed = body(proof, "left"), body(proof, "right")
    for edge in loops:
        # Four steps of one loop for each step of the other, found from the test runs alone.
        assert edge["left"][1:].count(scalar) == 4 * edge["right"][1:].count(packed) > 0
    # All edges without a loop together see a small part of the 120 steps that the bound allows.
    longest = max(edge["left"].count(scalar) for edge in alignment["edges"])
    assert longest * len(alignment["nodes"]) < 60


def body(folder, side):
    """The block with the loop: the one that stores."""
    blocks = data(folder, f"functions/{side}.json")["blocks"]
    (name,) = [n for n, block in blocks.items() if any(e["kind"] == "store" for e in block["events"])]
    return name


def test_v02_guesses_were_tested_and_what_was_dropped_is_listed(proof):
    alignment, invariants = data(proof, "alignment.json"), data(proof, "invariants.json")
    assert alignment["tried"][-1]["outcome"] == "proved"
    for split in ("held-out", "blind"):
        walks = alignment["walks"][split]
        tests = {json.loads(line)["test"] for line in (proof / "bundle" / "traces" / f"{split}.jsonl").read_text().splitlines()}
        assert walks.keys() == tests and all(walks.values())
    assert invariants["nodes"]
    for node in invariants["nodes"].values():
        assert node["kept"] and all(fact["reason"] for fact in node["dropped"])
    assert any(node["dropped"] for node in invariants["nodes"].values())


# ---------------------------------------------------------------- V03, a mutant


def test_v03_the_mutant_differs_in_one_operation():
    original, mutant = (image.load(path.read_bytes()) for path in PROGRAMS[1:])
    # The same places, permissions and contents, for data, constants and every other function.
    assert {s.name: s.address for s in original.symbols} == {s.name: s.address for s in mutant.symbols}
    assert [(s.address, s.size, s.permissions) for s in original.segments] == [(s.address, s.size, s.permissions) for s in mutant.segments]
    changed = {
        ours.address + n: (x, y)
        for ours, theirs in zip(original.segments, mutant.segments, strict=True)
        for n, (x, y) in enumerate(zip(ours.contents, theirs.contents, strict=True))
        if x != y
    }
    sizes = [f.symbol("s000").size for f in (original, mutant)]
    first = original.symbol("s000").address
    following = min(s.address for s in original.symbols if s.kind == "function" and s.address > first)
    for f, size in zip((original, mutant), sizes, strict=True):
        rest = f.segment(first, 1).contents[first + size - f.segment(first, 1).address :][: following - first - size]
        assert all("nop" in i.name for i in decode(rest, first + size))
    outside = {address: pair for address, pair in changed.items() if address not in range(first, following)}
    # Outside the function only its size changes, in the table that debuggers use to unwind the stack.
    assert list(outside.values()) == [tuple(sizes)]
    names = [[i.name for i in decode(f.code(f.symbol("s000")), first)] for f in (original, mutant)]
    # The loop starts at a multiple of eight again, so the assembler adds a nop in front of it.
    assert [n for n in names[1] if n not in ("psrldq", "nopl")] == names[0]
    assert len(names[1]) == len(names[0]) + 2
    assert rebuild.MUTANTS[MUTANT]["image"] == "tsvc-gcc-O3"


@pytest.mark.parametrize("pattern", PATTERNS)
@pytest.mark.parametrize("count", COUNTS)
def test_v03_exactly_one_lane_is_wrong(prepared, count, pattern):
    a, b = PATTERNS[pattern](1000), PATTERNS[pattern](5000)
    before = raw(a)
    found = runs(prepared, MUTANT, count, a, b)
    for side, wrong in (("left", None), ("right", LANE)):
        after = raw(kernel(count, a, b, wrong))
        for engine in ("unicorn", "native"):
            replay = found[side, engine]
            assert replay.result == "agrees", (side, engine, replay.detail)
            assert replay.output.changed == {A + n: byte for n, byte in enumerate(after) if byte != before[n]}
    if count:
        assert executed(found["right", "unicorn"]) >= {*PACKED, "psrldq"}


# ------------------------------------------------------------- V04, found again


def test_v04_nothing_in_the_case_says_where_the_mistake_is():
    one, other = (tomllib.loads((cases.CASES / f"{name}.toml").read_text()) for name in (CASE, MUTANT))
    changed = {key for key in one if one[key] != other[key]}
    assert changed == {"name", "title", "right"}
    assert {key for key in one["right"] if one["right"][key] != other["right"][key]} == {"binary", "sha256"}


def test_v04_the_same_pipeline_finds_the_difference(difference):
    found = judged(difference)
    assert (found["state"], found["verdict"], found["claims"]) == ("finished", "DIFFERENT", [])
    saved = data(difference, "counterexample.json")
    assert saved["confirmed"] is True
    count = int(saved["inputs"]["Rdi"], 16)
    assert 1 <= count <= 15
    # A complete entry state: arguments, every register, and all the memory that is compared.
    a, b = ([int.from_bytes(bytes.fromhex(saved["contents"][name])[4 * n :][:4], "little") for n in range(WORDS)] for name in "ab")
    place = int(saved["first difference"]["address"], 16)
    assert (place - A) // 4 % 4 == LANE and (place - A) // 4 < 8 * count
    independent = {r["side"]: r for r in saved["replayed on"] if r["independent"]}
    assert independent.keys() == {"left", "right"}
    for side, wrong in (("left", None), ("right", LANE)):
        assert independent[side]["result"] == "agrees"
        assert independent[side]["output"]["a"] == raw(kernel(count, a, b, wrong)).hex() == saved[side]["output"]["a"]
    values = [raw(kernel(count, a, b, wrong))[place - A] for wrong in (None, LANE)]
    assert [int(saved["first difference"][side], 16) for side in ("left", "right")] == values


def test_v04_the_packed_operation_ran_in_the_saved_run(difference):
    ran = next(r for r in data(difference, "counterexample.json")["replayed on"] if r["independent"] and r["side"] == "right")
    code = image.load(PROGRAMS[2].read_bytes())
    symbol = code.symbol("s000")
    (add,) = [i.address for i in decode(code.code(symbol), symbol.address) if i.name == "paddd"]
    assert any(int(first, 16) <= add <= int(last, 16) for first, last in (stretch.split("-") for stretch in ran["executed"]))


def test_v04_the_known_control_comes_out_as_foretold(prepared):
    for engine in ("unicorn", "native"):
        found = runs(prepared, MUTANT, 1, [0] * WORDS, [0] * WORDS, (engine,))
        left, right = (found[side, engine].output.changed for side in ("left", "right"))
        assert min(address for address in left if left[address] != right.get(address, 0)) == 0x60108C
        assert (left[0x60108C], right.get(0x60108C, 0)) == (1, 0)


# ---------------------------------------------------------------- V05, attacked


def reseal(folder):
    files = (p for p in folder.rglob("*") if p.is_file() and p.name != "manifest.json")
    manifest = json.loads((folder / "manifest.json").read_text())
    manifest["files"] = {p.relative_to(folder).as_posix(): bundle.digest(p) for p in files}
    (folder / "manifest.json").write_text(json.dumps(manifest))


def without_edge(folder, name):
    """The best that a forger can do: a smaller graph, with every query, number and hash made to fit it."""
    whole = bundle.read(folder)
    graph = make_graph(e for e in whole.graph.edges if whole.graph.edge_name(e) != name)
    alignment = json.loads((folder / "alignment.json").read_text())
    kept = {(tuple(e["left"]), tuple(e["right"])): e for e in alignment["edges"]}
    alignment["edges"] = [
        {**kept[e.left, e.right], "name": graph.edge_name(e), "from": graph.node_name(e.source), "to": graph.node_name(e.target)} for e in graph.edges
    ]
    alignment["nodes"] = {graph.node_name(n): list(n) for n in graph.nodes}
    (folder / "alignment.json").write_text(json.dumps(alignment))
    invariants = json.loads((folder / "invariants.json").read_text())
    invariants["nodes"] = {name: node for name, node in invariants["nodes"].items() if name in alignment["nodes"]}
    renamed = {whole.graph.edge_name(e): graph.edge_name(e) for e in graph.edges}
    for rank in invariants["ranks"]:
        rank["falls"] = {renamed[e]: amount for e, amount in rank["falls"].items() if e in renamed}
        rank["steady"] = [renamed[e] for e in rank["steady"] if e in renamed]
    (folder / "invariants.json").write_text(json.dumps(invariants))
    ranks = [
        dataclasses.replace(r, falls={e: n for e, n in r.falls.items() if e in graph.edges}, steady=tuple(e for e in r.steady if e in graph.edges))
        for r in whole.ranks
    ]
    entries, queries = [], folder / "obligations"
    for path in queries.glob("*.smt2"):
        path.unlink()
    for o in Rules(whole.problem, graph, whole.invariants).all(ranks):
        (queries / f"{o.id}.smt2").write_text(o.text())
        entries.append({**bundle.described(o, o.text()), "actual": o.expect})
    checks = graph_checks(graph, *(p.function for p in whole.problem.parties))
    (queries / "index.json").write_text(json.dumps({**whole.index, "graph checks": checks, "obligations": entries}))
    result = json.loads((folder / "result.json").read_text())
    result["counters"] |= {
        "nodes": len(graph.nodes),
        "edges": len(graph.edges),
        "facts kept": sum(len(node["kept"]) for node in invariants["nodes"].values()),
        "obligations": Counter(entry["kind"] for entry in entries),
        "obligations that hold": len(entries),
    }
    (folder / "result.json").write_text(json.dumps(result))
    reseal(folder)


def test_v05_a_proof_without_one_of_its_edges_is_rejected(proof, bitwuzla, tmp_path):
    edges = data(proof, "alignment.json")["edges"]
    assert all(edge["times seen"] for edge in edges)  # each is feasible, and some run took it
    for edge in edges:
        folder = tmp_path / edge["name"]
        shutil.copytree(proof / "bundle", folder)
        without_edge(folder, edge["name"])
        report = recheck(folder, bitwuzla)
        assert not report.accepted
        # Some state goes where no edge leads, or a loop has no way in or out.
        words = r"^coverage-\S+ (is sat, but the bundle says unsat|needs unsat and got sat, )|^there is no |cannot be reached|no way"
        assert all(re.search(words, p) for p in report.problems), report.problems


def test_v05_the_forger_would_succeed_with_the_whole_graph(proof, bitwuzla, tmp_path):
    """The same tools leave an acceptable bundle if they remove nothing. So it is the missing edge that counts above."""
    folder = tmp_path / "same"
    shutil.copytree(proof / "bundle", folder)
    without_edge(folder, None)
    report = recheck(folder, bitwuzla)
    assert report.accepted and report.shown == ["equivalence", "safety", "termination"]


def one_sided(job):
    if job.party.label == "R":
        raise engines.Skip("told to leave this side out")
    return engines.unicorn(job)


@pytest.mark.parametrize("sabotage", ["no engine", "one side"])
def test_v05_without_both_independent_runs_the_mutant_is_not_different(prepared, difference, bitwuzla, monkeypatch, capsys, sabotage):
    if sabotage == "no engine":
        monkeypatch.delitem(engines.ENGINES, "unicorn")
    else:
        monkeypatch.setitem(engines.ENGINES, "unicorn", engines.Engine(one_sided, True))
    wanted = [name for name in engines.ENGINES if name != "native"]
    outcome = run(prepared[MUTANT][0], bitwuzla, engines=wanted)
    assert (outcome.verdict, outcome.kind) == ("UNKNOWN", "unconfirmed")
    assert "no independent engine has run the" in outcome.reason
    # The saved difference is not confirmed either, whatever the evidence says about itself.
    assert main(["replay", str(difference / "bundle" / "counterexample.json")]) == 2
    assert "not confirmed: " in capsys.readouterr().out
    assert main(["recheck", str(difference / "bundle"), "--regenerate"]) == 2
    assert "UNCONFIRMED" in capsys.readouterr().out


# ---------------------------------------------------------------- V06, repeated


def test_v06_the_evidence_is_checked_without_packages_and_from_the_programs(proof, difference):
    for folder, verdict in ((proof, "EQUIVALENT"), (difference, "DIFFERENT")):
        run = json.loads((folder / "record.json").read_text())["run"]
        assert run["process"] == run["command"] and run["wall seconds"] > 0 and run["peak memory of the largest process kB"] > 0
        for name, (said, log) in reports(folder).items():
            assert said["accepted"] and said["verdict"] == verdict and said["queries"] == said["discharged"] > 0
            assert f"ACCEPTED: {verdict}" in log and ("lifted again and gave the same semantics" in log) == (name == "from the programs")


def test_v06_a_difference_needs_the_engine_for_machine_code(difference):
    """Without packages there is none, so there the difference stays open, and the check says so."""
    alone, again = reports(difference).values()
    assert "UNCONFIRMED" in alone[1] and alone[0]["exit status"] == 2 and "no independent engine has run the" in alone[0]["doubt"]
    assert again[0]["exit status"] == 0 and not again[0]["doubt"] and again[0]["open"] == []
    ran = {(r["engine"], r["side"], r["result"]) for r in again[0]["replays"] if r["independent"]}
    assert ran == {("unicorn", "left", "agrees"), ("unicorn", "right", "agrees")}


def test_v06_a_difference_without_a_list_of_loads_and_stores_does_not_count(difference):
    """The check accepts it, and says what is open. The judge gives no credit for it."""
    checks = {name: said for name, (said, _) in reports(difference).items()}
    evidence = judge.evidence_of(difference, judge.recorded(difference, FROZEN), FROZEN)
    about = evidence, FROZEN["comparisons"][MUTANT], FROZEN["solver"]
    assert list(judge.objections(checks, *about)) == []
    checks["from the programs"]["open"] = ["no independent engine has recorded what the left function loads and stores"]
    assert list(judge.objections(checks, *about)) == checks["from the programs"]["open"]


def test_v06_the_clean_check_really_has_no_packages():
    for package in ("angr", "unicorn", "capstone", "elftools", "networkx"):
        done = subprocess.run([sys.executable, "-I", "-S", "-c", f"import {package}"], capture_output=True, text=True)
        assert "ModuleNotFoundError" in done.stderr


def test_v06_the_source_counts_in_steps_of_eight():
    """So no legal input leaves a rest here. Other cases have to show that tails are handled."""
    source = (manifest.HERE / "sources" / "TSVC" / "clean.c").read_text()
    assert "TYPE s000(int count) {\n  for (int i = 0; i < count*8; i++) {\n    a[i] = b[i] + 1;\n  }" in source
