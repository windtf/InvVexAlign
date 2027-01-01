"""R1 and R2 of the review of the first four pull requests: what a saved proof says about itself does not count.

The checker once believed a label. A row of the index that called a failed comparison of the results a "rank" moved
it to the claim about termination, which nobody had made, and two functions that return 0 and 1 were accepted as
equivalent. It also believed an address range of 2**64 bytes, which is none at all in 64-bit arithmetic.
"""

import json
import pathlib
import shutil
from dataclasses import replace

import building
import evidence
import pytest
import toy
from evidence import edit, reseal, rows

from invexalign.alignment.verify import check, verify
from invexalign.cli import main
from invexalign.lifting.lift import IMAGE_BASES, lift_symbol, open_binary
from invexalign.model.case import from_mapping
from invexalign.model.graph import Edge, make_graph
from invexalign.model.machine import ENTRY, EXIT, STACK, Check, Load, Store
from invexalign.proof import bundle
from invexalign.proof.aliasing import Layout, addresses
from invexalign.proof.outcome import EQUIVALENT, UNDECIDED, Checked, Outcome, Settings
from invexalign.proof.recheck import recheck
from invexalign.proof.rules import EQUIVALENCE, SAFETY, TERMINATION, Rules, claim_of
from invexalign.smt.solver import Budget
from invexalign.smt.terms import add, bv, eq, low, var, zext

SIDE = {"binary": "none", "sha256": "0" * 64, "symbol": "f", "isa": "toy", "abi": "toy"}
BUFFER = {"name": "buffer", "base": "B", "count": "N", "stride": 4, "align": 4}
ALIGNED = {"the buffer is aligned": "(= ((_ extract 1 0) B) #b00)"}
INDEX = "obligations/index.json"


def toy_case(name, inputs, arguments, **contract):
    side = {**SIDE, "arguments": arguments}
    return from_mapping({"schema": 2, "name": name, "left": side, "right": side, "contract": {"inputs": inputs, **contract}}, building.ROOT)


def copied(folder, tmp_path, *changes):
    """A bundle with some changes, and with a manifest that fits again."""
    copy = tmp_path / "copy"
    shutil.copytree(folder, copy)
    for change in changes:
        change(copy)
    reseal(copy)
    return copy


def failed(row):
    return row["actual"] != row["expected"]


def called(kind):
    return lambda row: row.update(kind=kind)


# ---------------------------------------------------------- results 0 and 1


def constant(value):
    return toy.function("constant", toy.Block("+0", exits=toy.go(EXIT, pc=toy.RA, r=bv(value, 64))))


def lifted(case):
    """Both functions of a case as the tool reads them."""
    sides = (case.left, case.right)
    return [lift_symbol(open_binary(side.binary, side.abi, base), side.symbol, side.abi, case.contract) for side, base in zip(sides, IMAGE_BASES, strict=True)]


def again(bundle_, side):
    """Lift one function of a bundle again."""
    return lifted(bundle_.case)[side == "right"]


def straight(function):
    """The way through a function without branches."""
    [first] = function.successors(ENTRY)
    return ENTRY, first, EXIT


@pytest.fixture(scope="module", params=["toy", "machine code"])
def unequal(request, bitwuzla, tmp_path_factory):
    """Two functions with different results, and a bundle that calls them equivalent. All of its answers are honest."""
    if request.param == "toy":
        case, functions = toy_case("constants", {}, {}, returns=64), (constant(0), constant(1))
    else:
        case = building.case((building.X86, "mix.so", "mix_xor"), (building.X86, "mix.so", "mix_one_bit"), {"A": 32, "B": 32}, [], returns=32)
        functions = lifted(case)
    folder = tmp_path_factory.mktemp("unequal") / "claimed"
    checked = evidence.claim(folder, case, functions, [Edge(*map(straight, functions))], bitwuzla)
    [wrong] = [c for c in checked if not c.holds]
    assert (wrong.obligation.kind, wrong.answer.status) == ("output", "sat")
    return folder, wrong.obligation.id, again if request.param == "machine code" else None


def dropped(folder):
    """The failed rows are gone, and so are their questions."""
    for row in json.loads((folder / INDEX).read_text())["obligations"]:
        if failed(row):
            (folder / "obligations" / row["file"]).unlink()
    edit(INDEX, lambda data: data.update(obligations=[row for row in data["obligations"] if not failed(row)]))(folder)


LIES = {
    "nothing changed": [],
    "it is a rank": [rows(called("rank"), failed)],
    "it is of no kind": [rows(called("note"), failed)],
    "sat was wanted": [rows(lambda row: row.update(expected="sat"), failed)],
    "the solver said unsat": [rows(lambda row: row.update(actual="unsat"), failed)],
    "a rank, and sat was wanted": [rows(lambda row: row.update(kind="rank", expected="sat"), failed)],
    "the question is gone": [dropped],
    "nobody claims that they terminate": [rows(called("rank"), failed), edit("result.json", lambda data: data["claims"].pop())],
}


@pytest.mark.parametrize("lie", LIES)
def test_no_label_makes_two_different_results_equal(unequal, bitwuzla, tmp_path, lie):
    folder, name, lifter = unequal
    copy = copied(folder, tmp_path, *LIES[lie])
    for way in {None, lifter}:
        report = recheck(copy, bitwuzla, lifter=way)
        assert not report.accepted
        assert any(p.startswith(f"{name} ") or f" {name} " in p for p in report.problems), report.problems


# ------------------------------------------------ every kind against every other


def busy(function):
    """The same function, but at its start it needs an aligned buffer and keeps a register in its stack frame for a while."""
    head, slot = function.blocks["+0"], add(var("sp", 64), bv(-8, 64))
    events = (
        Check("+0", eq(low(toy.A, 2), bv(0, 2)), "a misaligned address"),
        Store("+0", slot, toy.N, region=STACK),
        Load("+0", slot, 8, var("load0", 64), region=STACK),
    )
    exits = tuple(replace(leave, after=leave.after + len(events)) for leave in head.exits)
    return replace(function, blocks={**function.blocks, "+0": replace(head, events=events, exits=exits)})


KINDS = {
    "strict": ("entry", "exits", "fault", "safety", "coverage", "preservation", "frame", "output", "rank"),
    "historical": ("entry", "exits", "fault", "trap", "stack", "code", "safety", "coverage", "preservation", "frame", "output", "rank"),
}


@pytest.fixture(scope="module")
def busy_proof(bitwuzla):
    """A real proof with obligations of every kind, for each profile."""
    found = {}
    for profile in KINDS:
        case = toy_case(f"busy-{profile}", {"B": 64, "N": 32}, {"B": "a", "N": "nw"}, regions=[BUFFER], profile=profile, assume=ALIGNED)
        functions = busy(toy.words()), busy(toy.pairs())
        outcome = verify(case.problem(*functions), Settings(bitwuzla, plan=case.tests), toy.confirm)
        assert outcome.verdict == EQUIVALENT, outcome.reason
        assert {c.obligation.kind for c in outcome.attempt.checked} == {*KINDS[profile]}
        assert all(c.holds for c in outcome.attempt.checked)
        found[profile] = case, functions, outcome.attempt
    return found


def pairs_of_kinds():
    """Each kind that the claim of equivalence needs, with each one that it does not."""
    for profile, kinds in KINDS.items():
        needed = [k for k in kinds if claim_of(k, profile) == EQUIVALENCE]
        yield from ((profile, k, other) for k in needed for other in kinds if other not in needed)


def asked_again(attempt, solver):
    return [replace(c, answer=solver.run_text(c.text, Budget())) for c in attempt.checked]


@pytest.mark.parametrize(("profile", "kind", "other"), list(pairs_of_kinds()))
def test_an_open_question_stays_open_whatever_it_is_called(busy_proof, bitwuzla, tmp_path, profile, kind, other):
    case, functions, attempt = busy_proof[profile]
    name = next(c.obligation.id for c in attempt.checked if c.obligation.kind == kind and not c.obligation.id.endswith("-layout"))
    solver = evidence.Memory(bitwuzla, {c.text: c.answer for c in attempt.checked}, frozenset([name]))

    evidence.retold(tmp_path / "claimed", case, functions, attempt, solver, asked_again(attempt, solver))
    copy = copied(tmp_path / "claimed", tmp_path, rows(called(other), failed), edit("result.json", evidence.status(claim_of(other, profile), "not proved")))
    report = recheck(copy, solver)
    assert not report.accepted
    wanted = "sat" if kind == "entry" else "unsat"
    assert f"{name} has '{kind}' for its kind, but the index says '{other}'" in report.problems
    assert f"{name} needs {wanted} and got unknown (reached its time limit), so there is no proof of equivalence" in report.problems
    assert (report.reproduced, report.discharged) == (report.queries, report.queries - 1)


# -------------------------------------------------- a real proof, told wrongly


@pytest.fixture(scope="module")
def told(busy_proof, bitwuzla, tmp_path_factory):
    """The bundle of each real proof, and a solver that remembers its answers."""
    found = {}
    for profile, (case, functions, attempt) in busy_proof.items():
        folder = tmp_path_factory.mktemp("told") / profile
        solver = evidence.Memory(bitwuzla, {c.text: c.answer for c in attempt.checked})
        evidence.retold(folder, case, functions, attempt, solver, attempt.checked)
        for claim in (SAFETY, TERMINATION) if profile == "historical" else (TERMINATION,):
            edit("result.json", evidence.status(claim, "proved"))(folder)
        reseal(folder)
        found[profile] = folder, solver, case
    return found


@pytest.mark.parametrize("profile", KINDS)
def test_the_real_proof_is_accepted(told, profile):
    folder, solver, _ = told[profile]
    report = recheck(folder, solver)
    assert report.accepted, report.problems


@pytest.mark.parametrize("profile", KINDS)
def test_the_real_proof_shows_all_that_it_claims(told, profile):
    folder, solver, case = told[profile]
    report = recheck(folder, solver, case=case)
    assert report.accepted, report.problems
    assert report.queries == report.reproduced == report.discharged > 0
    assert report.shown == [EQUIVALENCE, *([SAFETY] if profile == "historical" else []), TERMINATION]


def first(row):
    """Any row will do. This one is of a kind that every proof has."""
    return row["id"] == "output-e0-0" or (row["kind"] == "output" and row["id"].endswith("-0"))


LABELS = {
    "kind": ("coverage", "has 'output' for its kind, but the index says 'coverage'"),
    "purpose": ("nothing in particular", "for its purpose, but the index says 'nothing in particular'"),
    "about": ({}, "for its about, but the index says {}"),
    "expected": ("sat", "has 'unsat' for its expected, but the index says 'sat'"),
    "logic": ("QF_BV", "for its logic, but the index says 'QF_BV'"),
    "sha256": ("0" * 64, "for its sha256, but the index says '000"),
    "layout": ({"places": [], "gaps": []}, "the layout is for 0 addresses"),
    "note": ("checked by hand", "has something in the index that it cannot have: note"),
}


@pytest.mark.parametrize("key", LABELS)
def test_every_label_has_to_fit_even_where_nothing_is_wrong(told, tmp_path, key):
    folder, solver, _ = told["strict"]
    value, reason = LABELS[key]
    report = recheck(copied(folder, tmp_path, rows(lambda row: row.update({key: value}), first)), solver)
    assert not report.accepted and any(reason in p for p in report.problems), report.problems


@pytest.mark.parametrize("key", sorted(LABELS.keys() - {"layout", "note"}))
def test_no_label_may_be_missing(told, tmp_path, key):
    folder, solver, _ = told["strict"]
    report = recheck(copied(folder, tmp_path, rows(lambda row: row.pop(key), first)), solver)
    assert not report.accepted and any(f"for its {key}, but the index says None" in p or "KeyError: 'expected'" in p for p in report.problems), report.problems


def test_a_label_that_is_there_twice_is_refused(told, tmp_path):
    """One reader would take the first, another the second."""
    folder, solver, _ = told["strict"]

    def twice(copy):
        path = copy / INDEX
        path.write_text(path.read_text().replace('"kind": "output",', '"kind": "rank",\n   "kind": "output",', 1))

    [problem] = recheck(copied(folder, tmp_path, twice), solver).problems
    assert "index.json has two entries called kind" in problem


# ---------------------------------------------------------------- the claims


def line(name, word):
    return {"claim": evidence.CLAIMS[name], "status": word}


UNSHOWN = "the claims in result.json are not the ones that follow from the answers in the index"
CLAIMS = {
    "no claims": ([], UNSHOWN),
    "one is left out": ([line(EQUIVALENCE, "proved")], UNSHOWN),
    "one is there twice": ([line(EQUIVALENCE, "proved"), line(TERMINATION, "proved"), line(TERMINATION, "proved")], UNSHOWN),
    "another order": ([line(TERMINATION, "proved"), line(EQUIVALENCE, "proved")], UNSHOWN),
    "one that this contract does not have": ([line(EQUIVALENCE, "proved"), line(SAFETY, "proved"), line(TERMINATION, "proved")], UNSHOWN),
    "one that nobody knows": ([line(EQUIVALENCE, "proved"), line(TERMINATION, "proved"), {"claim": "they are fast", "status": "proved"}], UNSHOWN),
    "equivalence is not claimed": ([line(EQUIVALENCE, "not proved"), line(TERMINATION, "proved")], UNSHOWN),
    "less than was shown": ([line(EQUIVALENCE, "proved"), line(TERMINATION, "not proved")], UNSHOWN),
    "refuted": ([line(EQUIVALENCE, "refuted"), line(TERMINATION, "proved")], UNSHOWN),
}


@pytest.mark.parametrize("name", CLAIMS)
def test_the_claims_are_the_ones_that_the_answers_bear_out(told, tmp_path, name):
    folder, solver, _ = told["strict"]
    lines, reason = CLAIMS[name]
    report = recheck(copied(folder, tmp_path, edit("result.json", lambda data: data.update(claims=lines))), solver)
    assert report.problems == [reason]


def test_a_run_without_a_verdict_claims_nothing(told, tmp_path):
    folder, solver, _ = told["strict"]
    report = recheck(copied(folder, tmp_path, edit("result.json", lambda data: data.update(verdict="UNKNOWN"))), solver)
    assert report.problems == [UNSHOWN] and report.shown == []
    report = recheck(copied(folder, tmp_path / "other", edit("result.json", lambda data: data.update(verdict="PROVED"))), solver)
    assert "'PROVED' is not a verdict" in report.problems


@pytest.fixture(scope="module", params=["toy", "machine code"])
def endless(request, told, busy_proof, bitwuzla, tmp_path_factory):
    """A proof of equivalence with one open question about termination, and the bundle says so."""
    if request.param == "toy":
        case, functions, attempt = busy_proof["strict"]
    else:
        sides = [(building.X86, "bitflip.so", name) for name in ("flip_words", "flip_pairs")]
        case = building.case(*sides, {"B": 64, "N": 32}, [building.words("buffer", "B", "N")])
        outcome = building.verdict(lambda: case)
        assert outcome.verdict == EQUIVALENT, outcome.reason
        functions, attempt = [p.function for p in outcome.problem.parties], outcome.attempt
    [name, *_] = [c.obligation.id for c in attempt.checked if c.obligation.kind == "rank"]
    solver = evidence.Memory(bitwuzla, {c.text: c.answer for c in attempt.checked}, frozenset([name]))
    folder = tmp_path_factory.mktemp("endless") / "claimed"
    evidence.retold(folder, case, functions, attempt, solver, asked_again(attempt, solver))
    return folder, name, solver, again if request.param == "machine code" else None


def test_an_open_question_about_something_else_does_not_spoil_a_proof(endless):
    folder, _, solver, lifter = endless
    for way in {None, lifter}:
        report = recheck(folder, solver, lifter=way)
        assert report.accepted, report.problems


def test_what_is_open_is_said(endless):
    folder, name, solver, lifter = endless
    for way in {None, lifter}:
        report = recheck(folder, solver, lifter=way)
        assert report.shown == [EQUIVALENCE]
        assert report.lacking == {EQUIVALENCE: [], TERMINATION: [f"{name} needs unsat and got unknown (reached its time limit)"]}
        assert (report.reproduced, report.discharged) == (report.queries, report.queries - 1)


def test_but_it_cannot_be_claimed(endless, tmp_path):
    folder, name, solver, _ = endless
    report = recheck(copied(folder, tmp_path, edit("result.json", evidence.status(TERMINATION, "proved"))), solver)
    assert report.problems == [f"{name} needs unsat and got unknown (reached its time limit), so there is no proof of termination", UNSHOWN]


# --------------------------------------------------------------- everything else


def forgotten(text):
    return edit("result.json", lambda data: data["assumptions"].remove(next(a for a in data["assumptions"] if text in a)))


def told_of(**what):
    """Say something else about the function on the left."""
    return edit("result.json", lambda data: data["functions"]["left"].update(what))


STORIES = {
    "an assumption is left out": (forgotten("does not wrap"), "result.json has something else for its assumptions"),
    "another function": (told_of(symbol="g"), "result.json has something else for its functions"),
    "another program": (told_of(sha256="1" * 64), "result.json has something else for its functions"),
    "another case": (edit("result.json", lambda data: data.update(case="g")), "result.json has something else for its case"),
    "another memory mode": (edit("result.json", lambda data: data.update({"memory mode": "unknown"})), "result.json has something else for its memory mode"),
    "more obligations": (edit("result.json", lambda data: data["counters"]["obligations"].update(output=99)), "result.json counts"),
    "more that hold": (edit("result.json", lambda data: data["counters"].update({"obligations that hold": 99})), "result.json counts 99 obligations that hold"),
    "a manifest for another case": (edit("manifest.json", lambda data: data.update(case="g")), "manifest.json is about another case"),
    "a manifest for other programs": (edit("manifest.json", lambda data: data["binaries"].update(left="1" * 64)), "manifest.json is about another case"),
    "a counterexample": (lambda copy: (copy / "counterexample.json").write_text("{}"), "the verdict is EQUIVALENT, but there is a counterexample"),
    "solvers that disagree": (rows(lambda row: row.update({"second solver": {"actual": "sat", "seconds": 0}}), first), UNSHOWN),
    "no invariants": (lambda copy: (copy / "invariants.json").unlink(), "there is a graph, but no invariants.json"),
    "no graph": (edit("alignment.json", lambda data: data.update(edges=[], nodes={})), "cannot read the evidence"),
}


@pytest.mark.parametrize("name", STORIES)
def test_the_rest_of_the_bundle_has_to_fit_the_proof(told, tmp_path, name):
    folder, solver, _ = told["strict"]
    change, reason = STORIES[name]
    report = recheck(copied(folder, tmp_path, change), solver)
    assert not report.accepted and any(reason in p for p in report.problems), report.problems


@pytest.mark.parametrize("amount", [0, -1, 2**64, True, 1.0, "1"])
def test_a_rank_falls_by_a_number_that_the_solver_can_have(told, tmp_path, amount):
    """2**64 would be 0 in the question, and the number that falls would never have to be anything."""
    folder, solver, _ = told["strict"]

    def fall(data):
        falls = data["ranks"][0]["falls"]
        falls[next(iter(falls))] = amount

    [problem] = recheck(copied(folder, tmp_path, edit("invariants.json", fall)), solver).problems
    assert "a rank has to fall by a positive number of 64 bits" in problem or "a rank has to fall by a positive number of 32 bits" in problem


def test_two_places_with_one_name_for_their_questions(bitwuzla, tmp_path):
    """The name of a file has a dash where the place has a plus. So the questions about +1 and -1 are filed under one name.

    Here the block at -1 on the left has lost a way out, and only the question about +1 is in the bundle.
    """

    def forked(kept):
        """It goes by way of -1 if a is 7, and by way of +1 otherwise. Both tell 0 from other numbers, but -1 may forget the second case."""
        ways = toy.branch(eq(toy.A, bv(0, 64)), "+2", "+3")
        ends = [toy.Block(at, exits=toy.go(EXIT, pc=toy.RA, r=bv(0, 64))) for at in ("+2", "+3")]
        head = toy.Block("+0", exits=toy.branch(eq(toy.A, bv(7, 64)), "-1", "+1"))
        return toy.function("f", head, toy.Block("-1", exits=ways[:kept]), toy.Block("+1", exits=ways), *ends)

    case = toy_case("names", {"A": 64}, {"A": "a"}, returns=64)
    left, right = forked(1), forked(2)
    ways = [(ENTRY, "+0", middle, end, EXIT) for middle, end in (("-1", "+2"), ("+1", "+2"), ("+1", "+3"))]

    def answers(obligations, settings):
        """Every answer, but of two obligations with one name only the second."""
        kept = {o.id: o for o in obligations}.values()
        return [Checked(o, o.text(), settings.solver.run_text(o.text(), settings.budget)) for o in kept]

    checked = evidence.claim(tmp_path / "claimed", case, (left, right), [Edge(way, way) for way in ways], bitwuzla, answers=answers)
    assert all(c.holds for c in checked)
    report = recheck(tmp_path / "claimed", bitwuzla)
    assert not report.accepted and "two obligations are called exits-L-1" in report.problems


# ------------------------------------------------------ the question from outside


def test_a_bundle_is_held_against_the_case_that_somebody_asked_about(told, tmp_path, capsys):
    """This one is a proof, but only for short buffers. Nothing inside says that more was wanted."""
    folder, solver, narrow = told["strict"]
    asked = {**narrow.source, "contract": {key: value for key, value in narrow.source["contract"].items() if key != "assume"}}
    report = recheck(folder, solver, case=from_mapping(asked, building.ROOT))
    assert report.problems == ["the bundle answers another question than the case busy-strict. What differs: assume in the contract"]
    assert recheck(folder, solver).accepted and not recheck(folder, solver).pinned and recheck(folder, solver, case=narrow).pinned


CHANGES = {
    "the binary on the left": (("left", "sha256"), "1" * 64),
    "the function on the right": (("right", "symbol"), "g"),
    "the registers of the arguments on the left": (("left", "arguments"), {"B": "n", "N": "a"}),
    "inputs in the contract": (("contract", "inputs"), {"B": 64, "N": 8}),
    "regions in the contract": (("contract", "regions"), [{**BUFFER, "stride": 8}]),
    "returns in the contract": (("contract", "returns"), 32),
    "stack in the contract": (("contract", "stack"), 64),
    "profile in the contract": (("contract", "profile"), "historical"),
}


@pytest.mark.parametrize("what", CHANGES)
def test_every_part_of_the_question_counts(told, what):
    _, _, case = told["strict"]
    (table, key), value = CHANGES[what]
    data = json.loads(json.dumps(case.source))
    data[table][key] = value
    assert what in from_mapping(data, building.ROOT).differs(case)


def test_how_hard_to_try_is_not_part_of_the_question(told):
    _, _, case = told["strict"]
    data = json.loads(json.dumps(case.source)) | {"title": "other words", "tests": {"seed": 1}, "search": {"rounds": 1}, "solver": {"timeout_ms": 1}}
    assert from_mapping(data, building.ROOT).differs(case) == []


# ---------------------------------------------------------------- R2, as a whole


def order_case():
    """The two functions of the review for the toy machine. Q is the second byte of the buffer."""
    case = toy_case("order", {"B": 64, "Q": 64}, {"B": "a", "Q": "n"}, **ORDER)
    load, store = Load("+0", toy.N, 1, var("load0", 8)), Store("+0", add(toy.A, bv(1, 64)), bv(0, 8))
    exits = toy.go(EXIT, after=2, pc=toy.RA, r=zext(load.result, 64))
    return case, [toy.function(name, toy.Block("+0", events=events, exits=exits)) for name, events in (("stores", (store, load)), ("loads", (load, store)))]


ORDER = {
    "returns": 64,
    "assume": {"Q is the second byte": "(= Q (bvadd B #x0000000000000001))"},
    "regions": [{"name": "buffer", "base": "B", "count": 2, "stride": 1}],
}


@pytest.fixture(scope="module", params=["toy", "x86_64", "aarch64"])
def order(request):
    if request.param == "toy":
        return (*order_case(), None)
    sides = [(request.param, "order.so", name) for name in ("store_then_load", "load_then_store")]
    case = building.case(*sides, {"B": 64, "Q": 64}, ORDER["regions"], returns=64, assume=ORDER["assume"])
    return case, lifted(case), again


@pytest.mark.parametrize("gaps", [None, [], [[0, 1, 0, 0]], [[0, 1, 1, 1]], [[0, 1, 1, 2**63 - 1]], [[0, 1, -(2**63), 2**63 - 1]]], ids=str)
def test_no_layout_makes_another_order_the_same(order, bitwuzla, tmp_path, gaps):
    """The first loads the 0 that it has just stored, the second what was there before."""
    case, functions, lifter = order
    edges = [Edge(*map(straight, functions))]
    wrong = next(o for o in Rules(case.problem(*functions), make_graph(edges), {}).all() if "return values are equal" in o.purpose)
    places = [(0, 0), (1, 0), *[(1, 0)] * (len(addresses([a.term for a in wrong.assertions])) - 2)]
    split_up = None if gaps is None else evidence.divided(wrong.id, Layout(tuple(places), tuple(map(tuple, gaps))))
    checked = evidence.claim(tmp_path / "claimed", case, functions, edges, bitwuzla, answers=split_up)
    assert {c.obligation.id for c in checked if not c.holds} & {wrong.id, f"{wrong.id}-layout"}
    for way in {None, lifter}:
        report = recheck(tmp_path / "claimed", bitwuzla, lifter=way)
        assert not report.accepted
        blamed = {p.partition(" ")[0] for p in report.problems if "no proof of equivalence" in p}
        assert blamed and blamed <= {wrong.id, f"{wrong.id}-layout"}, report.problems


@pytest.fixture(scope="module", params=[building.X86, building.ARM])
def same_order(request, bitwuzla, tmp_path_factory):
    """The control has the same contract and the same graph. It differs only in how it comes by its 0."""
    sides = [(request.param, "order.so", name) for name in ("store_then_load", "store_then_load_again")]
    case = building.case(*sides, {"B": 64, "Q": 64}, ORDER["regions"], returns=64, assume=ORDER["assume"])
    functions, folder = lifted(case), tmp_path_factory.mktemp("same") / "claimed"
    checked = evidence.claim(folder, case, functions, [Edge(*map(straight, functions))], bitwuzla)
    assert all(c.holds for c in checked) and any(c.layout for c in checked)
    edit("result.json", evidence.status(TERMINATION, "proved"))(folder)
    reseal(folder)
    return folder, case


def test_the_same_order_in_other_registers_is_a_proof(same_order, bitwuzla):
    report = recheck(same_order[0], bitwuzla, lifter=again)
    assert report.accepted and report.regenerated, report.problems


def test_the_same_order_is_what_was_asked_about(same_order, bitwuzla):
    folder, case = same_order
    report = recheck(folder, bitwuzla, lifter=again, case=case)
    assert report.accepted and report.shown == [EQUIVALENCE, TERMINATION], report.problems


def test_equivalence_requires_an_alignment_from_the_start(tmp_path, bitwuzla):
    case = toy_case("no-alignment", {}, {}, returns=64)
    problem = case.problem(constant(0), constant(1))
    settings = Settings(bitwuzla)
    checked = check(list(Rules(problem, make_graph([]), {}).all()), settings)
    folder = tmp_path / "bundle"
    bundle.write(Outcome(UNDECIDED, "no alignment was found", "output", problem, settings, preliminary=checked), case, folder)
    edit("result.json", lambda data: data.update(verdict=EQUIVALENT, kind="proof"))(folder)
    edit("result.json", evidence.status(EQUIVALENCE, "proved"))(folder)
    reseal(folder)

    report = recheck(folder, bitwuzla)
    assert report.verdict == EQUIVALENT
    assert not report.accepted and report.shown == []
    assert report.problems == ["there is no alignment: the graph has no edge from the start"]


def test_recheck_rejects_an_output_query_relabelled_as_rank(tmp_path, bitwuzla):
    case = toy_case("relabelled-output", {}, {}, returns=64)
    functions = constant(0), constant(1)
    folder = tmp_path / "bundle"
    checked = evidence.claim(folder, case, functions, [Edge(*map(straight, functions))], bitwuzla)
    [wrong] = [item.obligation for item in checked if not item.holds]
    assert wrong.kind == "output"

    copy = copied(folder, tmp_path, rows(called("rank"), failed))
    report = recheck(copy, bitwuzla)
    assert not report.accepted
    assert f"{wrong.id} has 'output' for its kind, but the index says 'rank'" in report.problems


def test_recheck_rejects_a_distance_outside_signed_64_bits(tmp_path, bitwuzla):
    case, functions = order_case()
    folder = tmp_path / "bundle"
    checked = evidence.claim(folder, case, functions, [Edge(*map(straight, functions))], bitwuzla)
    [wrong] = [item.obligation for item in checked if not item.holds]
    distance = 2**64
    layout = {"places": [[0, 0], [1, 0], [1, 0]], "gaps": [[0, 1, 0, distance]]}
    copy = copied(folder, tmp_path, rows(lambda row: row.update(layout=layout), lambda row: row["id"] == wrong.id))

    report = recheck(copy, bitwuzla)
    assert not report.accepted
    assert any(f"{distance} is not a signed 64-bit distance" in problem for problem in report.problems), report.problems


def test_recheck_rejects_a_contract_without_output(tmp_path, bitwuzla):
    case = toy_case("no-output", {}, {}, returns=64)
    functions = constant(0), constant(1)
    folder = tmp_path / "bundle"
    evidence.claim(folder, case, functions, [Edge(*map(straight, functions))], bitwuzla)
    copy = copied(folder, tmp_path, edit("case.json", lambda data: data["contract"].pop("returns")))

    report = recheck(copy, bitwuzla)
    assert not report.accepted
    assert any("the contract has no output" in problem for problem in report.problems), report.problems


def test_recheck_requires_an_input_with_output(tmp_path, bitwuzla):
    case = toy_case(
        "empty-buffer",
        {"B": 64, "N": 32},
        {"B": "a", "N": "nw"},
        regions=[BUFFER],
        assume={"the buffer is empty": "(= N #x00000000)"},
    )
    functions = constant(0), constant(0)
    folder = tmp_path / "bundle"
    evidence.claim(folder, case, functions, [Edge(*map(straight, functions))], bitwuzla)

    report = recheck(folder, bitwuzla)
    assert not report.accepted
    assert any("entry-output needs sat and got unsat" in problem for problem in report.problems), report.problems


def test_recheck_rejects_waiving_the_rest_of_a_saved_register(tmp_path, bitwuzla):
    sides = [(building.X86, "places.so", name) for name in ("a_byte_in_rax", "a_byte_and_zeros_in_rbx")]
    data = building.described(*sides, {"X": 32}, [], results={"Low": 8})
    data["left"]["results"] = {"Low": "al"}
    data["right"]["results"] = {"Low": "bl"}
    case = from_mapping(data, building.ROOT)
    functions = lifted(case)
    folder = tmp_path / "bundle"
    checked = evidence.claim(folder, case, functions, [Edge(*map(straight, functions))], bitwuzla)
    [preservation] = [item for item in checked if "R preserves bits 8 to 63 of rbx" in item.obligation.purpose]
    assert not preservation.holds
    obligation = preservation.obligation
    waived = "returning bl waives preservation of rbx"
    copy = copied(folder, tmp_path, rows(lambda row: row.update(purpose=waived), lambda row: row["id"] == obligation.id))

    report = recheck(copy, bitwuzla)
    assert not report.accepted
    assert f"{obligation.id} has {obligation.purpose!r} for its purpose, but the index says {waived!r}" in report.problems


def xor_proof(folder, solver, *, change_return=False):
    side = (building.X86, "mix.so", "mix_xor")
    case = building.case(side, side, {"A": 32, "B": 32}, [], returns=32)
    functions = lifted(case)
    if change_return:
        functions = [return_zero(function) for function in functions]
    checked = evidence.claim(folder, case, functions, [Edge(*map(straight, functions))], solver)
    assert all(item.holds for item in checked)
    edit("result.json", evidence.status(TERMINATION, "proved"))(folder)
    reseal(folder)


def return_zero(function):
    _, location, _ = straight(function)
    block = function.blocks[location]
    [leave] = block.exits
    changed = replace(block, exits=(replace(leave, registers={**leave.registers, "rax": bv(0, 64)}),))
    return replace(function, blocks={**function.blocks, location: changed})


def test_regenerate_rejects_changed_block_semantics(tmp_path, capsys, bitwuzla):
    folder = tmp_path / "bundle"
    xor_proof(folder, bitwuzla, change_return=True)

    assert main(["recheck", str(folder)]) == 0
    assert capsys.readouterr().out.startswith("ACCEPTED: EQUIVALENT")
    assert main(["recheck", str(folder), "--regenerate"]) == 1
    said = capsys.readouterr().out
    assert "lifting the left binary again gives different block semantics:" in said and "REJECTED" in said


def truncate_binary(path):
    path.write_bytes(path.read_bytes()[:64])


@pytest.mark.parametrize(
    ("changed", "words"),
    [
        (pathlib.Path.unlink, "nobody can lift the left binary again: cannot read "),
        (truncate_binary, "functions/left.bin is not the binary that case.json names"),
    ],
    ids=["missing", "truncated"],
)
def test_regenerate_rejects_a_missing_or_truncated_binary(tmp_path, capsys, bitwuzla, changed, words):
    folder = tmp_path / "bundle"
    xor_proof(folder, bitwuzla)
    binary = folder / "functions" / "left.bin"
    assert binary.is_file()
    changed(binary)
    reseal(folder)

    assert main(["recheck", str(folder), "--regenerate"]) == 1
    said = capsys.readouterr().out
    assert words in said and "REJECTED" in said, said
