"""The bounded diagnostic mode: angr's own memory, with every address listed.

This mode exists to debug the lifter. It puts the buffer at one fixed address
and lets angr run both functions from entry to return, on symbolic contents.
Where an address is symbolic, angr has to list all its possible values. If
there are more than the limit, the run stops: nothing falls back to picking one.

angr is not taken at its word. Bitwuzla is asked whether an address was left
out, whether some input takes none of the paths that angr returned, and whether
the two functions can differ here. Yet whatever it answers, one buffer address
is not all of them, so this mode never proves equivalence.
"""

from __future__ import annotations

import logging
import operator
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import angr
from angr import claripy
from angr import sim_options as options
from angr.concretization_strategies.solutions import SimConcretizationStrategySolutions

from . import terms as t
from .case import Case
from .confirm import Replayer
from .contract import Contract, Party, Problem, Region
from .outcome import UNDECIDED, Outcome, Settings
from .rules import Obligation
from .semantics import FLAG_OPERATION, Translator, Untranslatable, location
from .smtlib import Assertion
from .solver import SAT
from .terms import Term
from .traces import FOUND, Sample, observe
from .verify import check, judge

#: Everything under which angr would skip an access, make up its result, ignore
#: a failure, or settle for some of the possibilities.
LOSSY = frozenset(
    {
        options.AVOID_MULTIVALUED_READS, options.AVOID_MULTIVALUED_WRITES,
        options.CONSERVATIVE_READ_STRATEGY, options.CONSERVATIVE_WRITE_STRATEGY,
        options.CONCRETIZE, options.CONCRETIZE_SYMBOLIC_WRITE_SIZES, options.UNSUPPORTED_FORCE_CONCRETIZE,
        options.BEST_EFFORT_MEMORY_STORING, options.UNSUPPORTED_BYPASS_ZERO_DEFAULT,
        options.ZERO_FILL_UNCONSTRAINED_MEMORY, options.ZERO_FILL_UNCONSTRAINED_REGISTERS,
        options.LAZY_SOLVES, options.APPROXIMATE_FIRST, options.UNDER_CONSTRAINED_SYMEXEC, options.EFFICIENT_STATE_MERGING,
        options.USE_SIMPLIFIED_CCALLS, options.UNICORN, options.SUPER_FASTPATH, options.CALLLESS, options.DO_RET_EMULATION,
        *(value for name, value in vars(options).items() if name.startswith(("BYPASS_", "APPROXIMATE_"))),
    }
)  # fmt: skip

BASE, STACK_TOP, RETURN = 0x500000000000, 0x7FFF00008000, 0x600000000000


class GaveUp(Exception):
    """This mode cannot list everything, so it says nothing."""

    def __init__(self, kind: str, reason: str):
        super().__init__(reason)
        self.kind = kind


@dataclass(frozen=True)
class Listed:
    """One access with a symbolic address, and all the addresses angr found for it."""

    at: str
    kind: str
    address: Term
    found: tuple[int, ...]
    #: What was known when the access happened.
    when: Term

    def to_json(self) -> dict:
        return {"at": self.at, "kind": self.kind, "addresses": len(self.found), "from": hex(self.found[0]), "to": hex(self.found[-1])}


@dataclass(frozen=True)
class Way:
    """One path from entry to return."""

    when: Term
    contents: tuple[Term, ...]
    result: Term
    listed: tuple[Listed, ...]


@dataclass
class Listing:
    """What angr found for both functions with one buffer size."""

    base: int
    size: int
    ways: list[list[Way]] = field(default_factory=list)

    def to_json(self, problem: Problem) -> dict:
        functions = {p.label: [[a.to_json() for a in way.listed] for way in ways] for p, ways in zip(problem.parties, self.ways, strict=True)}
        return {"buffer": hex(self.base), "bytes": self.size, "symbolic accesses on each path": functions}


def diagnose(case: Case, problem: Problem, projects: Sequence[angr.Project], settings: Settings, replay: Replayer | None = None) -> Outcome:
    """Run both functions in bounded mode. The verdict is DIFFERENT or UNKNOWN."""
    outcome = Outcome(UNDECIDED, "", "bounded", problem, settings)
    started = time.perf_counter()
    try:
        outcome.reason = _diagnose(case, problem, projects, settings, replay, outcome)
    except GaveUp as reason:
        outcome.kind, outcome.reason = reason.kind, str(reason)
    outcome.seconds["bounded run"] = time.perf_counter() - started
    return outcome


def _diagnose(case: Case, problem: Problem, projects: Sequence[angr.Project], settings: Settings, replay: Replayer | None, outcome: Outcome) -> str:
    """Fill in the outcome, and return the reason for its verdict."""
    _check(problem)
    paths = accesses = 0
    for size in _sizes(case):
        listing = Listing(BASE + (case.tests.residues or (0,))[-1], size)
        for project, party in zip(projects, problem.parties, strict=True):
            listing.ways.append(list(_explore(project, party, problem, listing, case.memory.max_targets, settings.plan.limit)))
        outcome.diagnosis.append(listing.to_json(problem))
        checked = check(list(_questions(problem, listing)), settings)
        outcome.preliminary += checked
        for item in checked:
            if item.obligation.kind == "difference" and item.answer.status == SAT:
                pair = observe(problem, _sample(item.obligation, problem, listing, settings), settings.plan.limit)
                if pair is not None:
                    outcome.pairs.append(pair)
                    if judge(outcome, [pair], replay):
                        return outcome.reason
            if not item.holds:
                raise GaveUp("bounded", f"bounded memory mode: cannot show that {item.obligation.purpose} ({item.answer.status})")
        paths += sum(map(len, listing.ways))
        accesses += sum(len(w.listed) for ways in listing.ways for w in ways)
    return (
        f"the bounded memory mode never proves equivalence. With the buffer at {listing.base:#x} it followed all {paths} paths, "
        f"listed every address of {accesses} symbolic accesses, and found no difference"
    )


def to_claripy(term: Term, values: Mapping[str, Any]) -> Any:
    """The opposite of :class:`Translator`, for the conditions in a contract."""
    args = [to_claripy(a, values) for a in term.args]
    if term.op in _BINARY:
        return _BINARY[term.op](*args)
    match term.op:
        case "const":
            return claripy.BoolV(term.param) if term.sort == t.BOOL else claripy.BVV(term.param, term.sort)
        case "var":
            return values[str(term.param)]
        case "not":
            return claripy.Not(*args)
        case "and":
            return claripy.And(*args)
        case "or":
            return claripy.Or(*args)
        case "ite":
            return claripy.If(*args)
        case "bvnot":
            return ~args[0]
        case "bvneg":
            return -args[0]
        case "concat":
            return claripy.Concat(*args)
        case "extract":
            return args[0][term.param[0] : term.param[1]]  # type: ignore[index]
        case "zero_extend":
            return args[0].zero_extend(term.sort - args[0].length)  # type: ignore[operator]
        case "sign_extend":
            return args[0].sign_extend(term.sort - args[0].length)  # type: ignore[operator]
    raise GaveUp("bounded", f"bounded memory mode: no way to tell angr about {term.op}")


_BINARY: dict[str, Callable[[Any, Any], Any]] = {
    "=": operator.eq, "bvadd": operator.add, "bvsub": operator.sub, "bvmul": operator.mul, "bvudiv": operator.floordiv, "bvurem": operator.mod,
    "bvsdiv": lambda a, b: a.SDiv(b), "bvsrem": lambda a, b: a.SMod(b), "bvand": operator.and_, "bvor": operator.or_, "bvxor": operator.xor,
    "bvshl": operator.lshift, "bvlshr": claripy.LShR, "bvashr": operator.rshift,
    "bvult": claripy.ULT, "bvule": claripy.ULE, "bvslt": claripy.SLT, "bvsle": claripy.SLE,
}  # fmt: skip


def _sizes(case: Case) -> list[int]:
    """Buffer sizes in bytes: the one in the contract, or those of the training runs."""
    if not case.contract.regions:
        return [0]
    region = _buffer(case.contract)
    counts = [int(region.count.value)] if region.count.is_const else sorted(set(case.tests.training))
    return [count * region.stride for count in counts]


def _check(problem: Problem) -> None:
    """Refuse what this mode has no words for."""
    contract = problem.contract
    unknown = contract.results, contract.on_entry, contract.shared_stack, contract.before_return, contract.left_out, not contract.compares_memory
    if any(unknown):
        raise GaveUp("bounded", "bounded memory mode: it knows only one return value, a private stack, and conditions on the inputs alone")
    places = [(party.abi, party.carries(item)) for party in problem.parties for item in contract.inputs]
    if any(place.low or abi.registers.get(place.register) != 64 for abi, place in places):
        raise GaveUp("bounded", "bounded memory mode: every input has to be in a general register")


def _buffer(contract: Contract) -> Region:
    """The one region that this mode can deal with."""
    if len(contract.regions) != 1 or contract.regions[0].base.is_const:
        raise GaveUp("bounded", "bounded memory mode: it handles one buffer, whose address is an argument")
    return contract.regions[0]


# ------------------------------------------------------------------- running


def _explore(project: angr.Project, party: Party, problem: Problem, listing: Listing, limit: int, steps: int) -> Iterator[Way]:
    """Let angr follow every path of one function."""
    function = party.function
    if function.unsupported:
        raise GaveUp("unsupported", f"bounded memory mode: {function.symbol} has an instruction that is not supported: {function.unsupported[0]}")
    translate = Translator({})
    for item in _symbols(problem, listing):
        translate.variables[str(item.param)] = item
    state = _start(project, party, problem, listing, translate)
    state.memory.read_strategies = [SimConcretizationStrategySolutions(limit, exact=True)]
    state.memory.write_strategies = [SimConcretizationStrategySolutions(limit, exact=True)]
    _watch(state, party, problem, listing, limit, translate)
    for end in _returned(project, state, function.symbol, steps):
        try:
            contents = tuple(translate(end.memory.load(listing.base + i, 1, inspect=False)) for i in range(listing.size))
            result = translate(end.registers.load(*project.arch.registers[party.abi.result]))
            yield Way(_condition(end, translate), contents, result, end.globals["listed"])
        except Untranslatable as reason:
            raise GaveUp("bounded", f"bounded memory mode: {reason}") from reason


def _watch(state: Any, party: Party, problem: Problem, listing: Listing, limit: int, translate: Translator) -> None:
    """Write down every address that angr splits into cases, and check all of them against the contract."""
    symbol, start = party.function.symbol, party.function.address
    state.globals["listed"] = ()
    # angr warns that it makes up bytes nobody wrote. Those outside the contract
    # end the run below, and the translator knows no name for the others.
    logging.getLogger("angr.storage").setLevel(logging.ERROR)

    def split(now: Any) -> None:
        found, kind = now.inspect.attrs.address_concretization_result, now.inspect.attrs.address_concretization_action
        at = location(now.scratch.ins_addr, start)
        if found is None:
            raise GaveUp("addresses", f"the {kind} at {at} in {symbol} has more than {limit} possible addresses, the limit of the bounded memory mode")
        access = Listed(at, kind, translate(now.inspect.attrs.address_concretization_expr), tuple(sorted(found)), _condition(now, translate))
        now.globals["listed"] = (*now.globals["listed"], access)

    def done(now: Any, kind: str, address: Any, size: int) -> None:
        places = now.globals["listed"][-1].found if now.solver.symbolic(address) else (now.solver.eval_one(address),)
        for place in places:
            if not _allowed(problem, party, listing, kind, place, size):
                what = f"{kind} of {size} bytes at {location(now.scratch.ins_addr, start)}"
                raise GaveUp("safety", f"safety failure in {symbol}: {what} touches {place:#x}, outside the buffer and the stack")

    state.inspect.b("address_concretization", when=angr.BP_AFTER, action=split)
    state.inspect.b("mem_read", when=angr.BP_AFTER, action=lambda s: done(s, "load", s.inspect.attrs.mem_read_address, s.inspect.attrs.mem_read_length))
    state.inspect.b("mem_write", when=angr.BP_AFTER, action=lambda s: done(s, "store", s.inspect.attrs.mem_write_address, s.inspect.attrs.mem_write_length))


def _returned(project: angr.Project, state: Any, symbol: str, steps: int) -> list[Any]:
    """Every state that reaches the return address. Anything else that happens ends the run."""
    manager = project.factory.simulation_manager(state, save_unconstrained=True)
    for _ in range(steps):
        manager.step()
        for failed in manager.errored:
            raise GaveUp("bounded", f"bounded memory mode: angr failed in {symbol} with {failed.error}") from failed.error
        if manager.unconstrained:
            raise GaveUp("bounded", f"bounded memory mode: {symbol} jumps to an unknown address")
        manager.move("active", "returned", lambda s: s.addr == RETURN)
        if not manager.active:
            return manager.stashes["returned"]
    raise GaveUp("budget", f"bounded memory mode: {symbol} did not return within {steps} steps")


def _start(project: angr.Project, party: Party, problem: Problem, listing: Listing, translate: Translator) -> Any:
    """The state at function entry. Every register and every byte has a name."""

    def symbol(name: str) -> Any:
        return claripy.BVS(name, translate.variables[name].sort, explicit_name=True)

    abi, arch = party.abi, project.arch
    state = project.factory.blank_state(addr=party.function.address, mode="symbolic", remove_options=set(LOSSY), add_options={options.STRICT_PAGE_ACCESS})
    values = {name: symbol(f"{party.label}.{name}0") for name in abi.registers}
    fixed = _fixed(problem, listing)
    inputs = {i.name: claripy.BVV(fixed[i.name], i.bits) if i.name in fixed else symbol(i.name) for i in problem.contract.inputs}
    for item in problem.contract.inputs:
        register, _ = abi.view(party.arguments[item.name])
        values[register] = inputs[item.name] if item.bits == 64 else values[register][63 : item.bits].concat(inputs[item.name])
    top = STACK_TOP + abi.stack_residue
    values[abi.stack_pointer] = claripy.BVV(top, 64)
    values |= {name: claripy.BVV(number, 64) for name, number in abi.fixed.items()}
    # "The flags are a copy of cc_dep1", which is a symbol: so they can be anything.
    values[FLAG_OPERATION] = claripy.BVV(0, 64)
    if abi.link_register:
        values[abi.link_register] = claripy.BVV(RETURN, 64)
    for name, value in values.items():
        state.registers.store(arch.registers[name][0], value)
    state.memory.map_region(listing.base & ~0xFFF, (listing.base & 0xFFF) + max(listing.size, 1), 3)
    bottom = (top - problem.contract.stack) & ~0xFFF
    state.memory.map_region(bottom, top + 16 - bottom, 3)
    for i in range(listing.size):
        state.memory.store(listing.base + i, symbol(f"M{i}"), inspect=False)
    if not abi.link_register:
        state.memory.store(top, claripy.BVV(RETURN, 64), endness=arch.memory_endness, inspect=False)
    state.solver.add(*(to_claripy(condition, inputs) for _, condition in problem.contract.assume))
    return state


def _fixed(problem: Problem, listing: Listing) -> dict[str, int]:
    """The inputs that this mode gives one value."""
    if not problem.contract.regions:
        return {}
    region = _buffer(problem.contract)
    count = {} if region.count.is_const else {str(region.count.param): listing.size // region.stride}
    return {str(region.base.param): listing.base, **count}


def _symbols(problem: Problem, listing: Listing) -> Iterator[Term]:
    for item in problem.contract.inputs:
        yield t.var(item.name, item.bits)
    for party in problem.parties:
        for name in party.abi.registers:
            yield t.var(f"{party.label}.{name}0", party.abi.registers[name])
    for i in range(listing.size):
        yield t.var(f"M{i}", 8)


def _condition(state: Any, translate: Translator) -> Term:
    return t.and_(*(translate(c) for c in state.solver.constraints))


def _allowed(problem: Problem, party: Party, listing: Listing, kind: str, first: int, size: int) -> bool:
    """Whether the contract lets this function touch these bytes."""
    last, reads = first + size, kind == "load"
    top = STACK_TOP + party.abi.stack_residue
    ranges = [(top - problem.contract.stack, top + (party.abi.return_slot if reads else 0))]
    if any(reads or r.writable for r in problem.contract.regions):
        ranges.append((listing.base, listing.base + listing.size))
    if reads:
        ranges.append(party.function.image)
    return any(a <= first and last <= b for a, b in ranges)


# ------------------------------------------------------------------ checking


def _questions(problem: Problem, listing: Listing) -> Iterator[Obligation]:
    """What Bitwuzla has to confirm about angr's listing."""
    widths = {i.name: i.bits for i in problem.contract.inputs}
    here = [Assertion(t.eq(t.var(name, widths[name]), t.bv(value, widths[name])), "the case at hand") for name, value in _fixed(problem, listing).items()]
    known = (*here, *(Assertion(c, f"contract: {text}") for text, c in problem.contract.assume))

    def ask(name: str, kind: str, purpose: str, *situation: Assertion) -> Obligation:
        return Obligation(f"bounded-{listing.size}-{name}", kind, purpose, known, situation, refs={"bytes": listing.size})

    for party, ways in zip(problem.parties, listing.ways, strict=True):
        side = party.label
        for w, way in enumerate(ways):
            for a, access in enumerate(way.listed):
                others = t.and_(*(t.ne(access.address, t.bv(found, 64)) for found in access.found))
                purpose = f"{side}'s {access.kind} at {access.at} has no address besides the {len(access.found)} that were listed"
                yield ask(f"{side}{w}-address{a}", "listing", purpose, Assertion(access.when, "the access is reached"), Assertion(others, "at another address"))
        missed = t.not_(t.or_(*(way.when for way in ways)))
        yield ask(f"{side}-paths", "listing", f"every input takes one of the {len(ways)} paths of {side}", Assertion(missed, "no listed path is taken"))
    lefts, rights = listing.ways
    for i, a in enumerate(lefts):
        for j, b in enumerate(rights):
            seen = any(r.observable for r in problem.contract.regions)
            unequal = [t.ne(x, y) for x, y in zip(a.contents, b.contents, strict=True)] if seen else []
            if problem.contract.returns is not None:
                unequal.append(t.ne(t.low(a.result, problem.contract.returns), t.low(b.result, problem.contract.returns)))
            yield ask(
                f"L{i}-R{j}-difference", "difference", f"path {i} of L and path {j} of R give the same result with {listing.size} bytes",
                Assertion(a.when, "L's path"), Assertion(b.when, "R's path"), Assertion(t.or_(*unequal), "some output differs"),
            )  # fmt: skip


def _sample(obligation: Obligation, problem: Problem, listing: Listing, settings: Settings) -> Sample:
    """The input on which the two functions differ, as a test."""
    names = [i.name for i in problem.contract.inputs]
    want = [*(t.var(i.name, i.bits) for i in problem.contract.inputs), *(t.var(f"M{i}", 8) for i in range(listing.size))]
    values = [int(v) for v in settings.solver.check(obligation.assertions, settings.budget, want=want).values]
    contents = {r.name: bytes(values[len(names) :]) for r in problem.contract.regions}
    return Sample("bounded-0", FOUND, dict(zip(names, values, strict=False)), contents, seed="bounded")
