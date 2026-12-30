#!/usr/bin/env python3
"""Show that a proof by InvVexAlign implies the authors' claim about the same two functions.

    python3 parity/transfer.py [CASE...]          ask the questions again, for all comparisons if none is named
    python3 parity/transfer.py --check            the same for all, and compare with transfer.json
    python3 parity/transfer.py --write            the same for all, and write transfer.json
    python3 parity/transfer.py CASE --files DIR   keep the questions as SMT-LIB files

Both tools start two functions in two states and compare what they leave behind, but their
states are not made of the same parts. ``Theirs`` is the pair of states of the authors'
checker, built from the command that starts it and from the rules in contracts.toml. A table,
``Theirs.to_ours``, says what each part of our state is in terms of theirs. It has an entry
for everything, so each of their states has one of ours. Then three things are left to show,
and Bitwuzla shows them for all states at once:

* **domain**: if their assumptions hold in a state, ours hold in the state that belongs to it.
  So our proof speaks about every input that their claim speaks about.
* **outputs**: if both functions end as our proof says, all that they compare is equal.
* **admits**: the inputs that the claim must not leave out by accident are there.

What is not a statement about states is checked on the code of the two functions:

* **stack**: they keep a separate array for accesses whose base register is rsp or rbp. We
  decide in another way which accesses go to the stack. Both have to agree on every access.
* **constants**: where we take the contents of read-only memory from the program file, their
  checker is told the same bytes.
* **direction**: the direction flag is part of our state but not of theirs. No function reads it.

If the answer is another one, each part of the question is asked alone. So the reason names an
input that the contract leaves out, or a result that it does not compare.

transfer.json keeps the answers about the case files. It gives no run any credit. Whenever judge.py
takes a proof for a proof of the claim, it has asked all of this just then, and about the functions and
the contract in the evidence itself.

One difference is on purpose. They model a product of two integers, and every floating-point
operation, as an unknown function, and their claim is about real programs only because the
real operation is one such function. We multiply integers exactly. So a proof of ours is
about the real product, and says nothing about other functions that might take its place.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import pathlib
import re
import sys
import tempfile
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field

import contracts
import manifest

import cases
from invexalign import decoding
from invexalign.case import Case, load
from invexalign.contract import WITNESS, Problem
from invexalign.machine import PUBLIC, STACK, Check, Function
from invexalign.smtlib import Assertion, Reader, script
from invexalign.solver import SAT, UNSAT, Budget, Solver, find_bitwuzla, in_parallel
from invexalign.terms import Term, bv, eq, low, ne, not_, or_, read, select, sub, substitute, ugt, ule, ult, var, variables, zext

HERE = pathlib.Path(__file__).resolve().parent
RECORD = HERE / "transfer.json"
BUDGET = Budget(timeout_ms=60_000)
GENERAL = ("rax", "rbx", "rcx", "rdx", "rsi", "rdi", "rbp", "rsp", *(f"r{n}" for n in range(8, 16)))
VECTORS = tuple(f"ymm{n}" for n in range(16))
#: Instructions that use the stack without naming an address.
IMPLICIT = ("push", "pop", "call", "ret", "leave")


@dataclass(frozen=True)
class Question:
    """One query, and the answer without which the claim does not carry over."""

    name: str
    says: str
    assertions: tuple[Assertion, ...]
    expect: str = UNSAT
    #: What the last assertion is made of, and the values that tell one input from another. Both are for a wrong answer.
    parts: tuple[Assertion, ...] = ()
    shown: Mapping[str, Term] = field(default_factory=dict)

    def text(self) -> str:
        return script(self.assertions, comments=[self.says, f"expected: {self.expect}"])

    def because(self, solver: Solver) -> list[str]:
        """What a wrong answer comes from: each part that can be true, with the values of an input for which it is."""
        found = []
        for part in self.parts:
            about = variables(part.term)
            shown = {name: term for name, term in self.shown.items() if variables(term).keys() <= about.keys()}
            answer = solver.check([*self.assertions[:-1], part], BUDGET, want=list(shown.values()))
            if answer.status == SAT:
                values = [f"{name} = {value if value < 10 else hex(value)}" for name, value in zip(shown, map(int, answer.values), strict=True)]
                found.append(part.note + (f", as with {' and '.join(values)}" if values else ""))
        return found


class Theirs:
    """A pair of states of the authors' checker. Its two functions are called target and rewrite there."""

    SIDES = ("target", "rewrite")

    def __init__(self, contract: contracts.Contract):
        self.contract = contract

    @staticmethod
    def register(side: str, name: str) -> Term:
        """A 64-bit register, or the low 128 bits of a vector register."""
        if name.startswith("xmm"):
            return low(var(f"{side}.y{name[1:]}", 256), 128)
        return var(f"{side}.{name}", 64)

    @staticmethod
    def heap(side: str) -> Term:
        return var(f"{side}.heap", "Heap")

    @staticmethod
    def stack(side: str) -> Term:
        return var(f"{side}.stack", "Heap")

    @staticmethod
    def rounding(side: str) -> Term:
        return var(f"{side}.rounding", 2)

    # .............................................................. the claim

    def assumptions(self) -> Iterator[Assertion]:
        """What their claim takes for granted when both functions start."""
        target, rewrite = self.SIDES
        for name in self.contract.entry:
            yield Assertion(eq(self.register(target, name), self.register(rewrite, name)), f"--def_in: {name}")
        yield Assertion(eq(self.rounding(target), self.rounding(rewrite)), "--def_in: the rounding mode, which they add")
        yield Assertion(eq(self.heap(target), self.heap(rewrite)), "both start from the same memory")
        for text, term in assumed(self.contract.assume, self.register):
            yield Assertion(term, f"--assume: {text}")
        if self.contract.rodata:
            for address, byte in sorted(manifest.their_constants().items()):
                for side in self.SIDES:
                    yield Assertion(eq(select(self.heap(side), bv(address, 64)), bv(byte, 8)), f"--rodata: {address:#x} in {side}")

    def differences(self, leave: Mapping[str, Mapping[str, Term]]) -> Iterator[Assertion]:
        """All that their claim rules out about the two states that the functions leave behind."""
        target, rewrite = (leave[side] for side in self.SIDES)
        for name in self.contract.exit:
            yield Assertion(ne(target[name], rewrite[name]), f"they compare {name}, and it can still differ")
        yield Assertion(ne(select(target["heap"], WITNESS), select(rewrite["heap"], WITNESS)), "they compare all of memory, and a byte can still differ")

    # ................................................................ the map

    def to_ours(self, problem: Problem) -> dict[str, Term]:
        """What each part of our pair of states is, in terms of theirs."""
        found = {name.capitalize(): self.register(self.SIDES[0], name) for name in contracts.inputs(self.contract)}
        for side, party in zip(self.SIDES, problem.parties, strict=True):
            now = {name: self.register(side, name) for name in GENERAL}
            now |= {name: var(f"{side}.{name}", 256) for name in VECTORS}
            now |= {PUBLIC: self.heap(side), STACK: self.stack(side), "sseround": zext(self.rounding(side), 64), "d": bv(1, 64)}
            now |= {name: var(f"{side}.{name}", 64) for name in party.abi.registers if name.startswith("cc_")}
            found |= {f"{party.label}.{name}": term for name, term in now.items()}
            found |= {f"{party.label}.{name}0": term for name, term in now.items() if f"{party.label}.{name}" in party.moving}
            found[f"{party.label}.return"] = read(self.stack(side), self.register(side, "rsp"), 8)
        return found

    def after(self, problem: Problem) -> dict[str, dict[str, Term]]:
        """The states they compare when both functions are done, in terms of the last pair of states of ours.

        A run of theirs ends in front of the last instruction, ret, so the stack pointer is 8 lower.
        """
        found = {}
        for side, party in zip(self.SIDES, problem.parties, strict=True):
            now = {name: party.now(name) for name in GENERAL}
            found[side] = {**now, "rsp": sub(now["rsp"], bv(8, 64)), "heap": problem.heaps[self.SIDES.index(side)]}
        return found


def assumed(text: str, register) -> list[tuple[str, Term]]:
    """Read the formula on their command line. Its numbers have 64 bits, and its comparisons are unsigned."""
    compare = {"<=": ule, "<": ult, ">": ugt}
    found = []
    for part in text.split("&") if text else ():
        match = re.fullmatch(r"\(?t_%(\w+)(<=|<|>)(\d+)\)?", part)
        if match is None:
            raise contracts.ContractError(f"cannot read {part!r} in the assumption {text!r}")
        found.append((part, compare[match[2]](register("target", match[1]), bv(int(match[3]), 64))))
    return found


# ----------------------------------------------------------------- questions


def questions(contract: contracts.Contract, problem: Problem) -> list[Question]:
    theirs = Theirs(contract)
    to_ours = theirs.to_ours(problem)
    start = tuple(theirs.assumptions())
    facts = [*problem.everywhere, *problem.at_entry]
    needs = [Assertion(a.term, a.note) for a in problem.domain()] + [Assertion(f.term, f.text) for f in facts]
    fails = [Assertion(not_(a.term), a.note) for a in problem.domain()] + [Assertion(f.violation, f.text) for f in facts]
    missing = {name for name in variables(*(f.term for f in fails)) if name not in to_ours} - {WITNESS.param}
    if missing:
        raise contracts.ContractError(f"{contract.id}: the map says nothing about {', '.join(sorted(missing))}")
    ours = tuple(Assertion(substitute(a.term, to_ours), f"ours: {a.note}") for a in needs)
    fails = [Assertion(substitute(f.term, to_ours), f"ours asks for this: {f.note}. Theirs is also about other inputs") for f in fails]
    inputs = {name: theirs.register("target", name) for name in contract.entry if name in GENERAL}
    conclusion, results = _conclusion(theirs, problem, to_ours)
    found = [
        Question(
            "domain",
            f"{contract.id}: every state that their claim allows is one that ours allows",
            (*start, Assertion(or_(*(f.term for f in fails)), "something that we assume does not hold")),
            parts=tuple(fails),
            shown=inputs,
        ),
        Question(
            "outputs",
            f"{contract.id}: after our conclusion, everything that they compare is equal",
            (*start, *conclusion, Assertion(or_(*(r.term for r in results)), "something that they compare is different")),
            parts=results,
        ),
    ]
    for number, (text, term) in enumerate(_classes(contract, theirs)):
        found.append(Question(f"admits-{number}", f"{contract.id}: their claim and ours both allow {text}", (*start, *ours, Assertion(term, text)), SAT))
    return found


def _conclusion(theirs: Theirs, problem: Problem, to_ours: Mapping[str, Term]) -> tuple[tuple[Assertion, ...], tuple[Assertion, ...]]:
    """What we conclude, and each thing that they compare and that would then be different."""
    # What a function writes has a value of its own at the end. Everything else is as it was at the start.
    first = {name: term for name, term in to_ours.items() if name not in problem.moving}
    concluded = tuple(Assertion(substitute(f.term, first), f"we conclude: {f.text}") for f in problem.at_exit)
    return concluded, tuple(Assertion(substitute(a.term, first), a.note) for a in theirs.differences(theirs.after(problem)))


def _classes(contract: contracts.Contract, theirs: Theirs) -> Iterator[tuple[str, Term]]:
    names = {name: theirs.register("target", name) for name in GENERAL}
    for text, term in contract.must_admit.items():
        yield text, Reader(names).read(term)


# ------------------------------------------------------------------ the code


def stack_accesses(function: Function) -> list[str]:
    """Accesses that we put on the stack and they do not, or the other way round."""
    found = []
    lines = {f"+{i.address - function.address:#x}": i for i in decoding.decode(function.code, function.address)}
    for block in function.blocks.values():
        for event in block.events:
            if isinstance(event, Check):
                continue
            line = lines[event.at]
            bases = {o.base for o in line.operands if isinstance(o, decoding.Memory)}
            theirs = bool(bases & {"rsp", "rbp"}) if bases else line.name.split()[-1].removesuffix("q") in IMPLICIT
            if theirs != (event.region == STACK):
                found.append(f"{function.symbol}{event.at}: {line} goes to the {event.region} here, but not in their model")
    return found


def constants(contract: contracts.Contract, function: Function) -> list[str]:
    """Constants of the image that we use and their checker is not told about, or is told something else."""
    told = manifest.their_constants() if contract.rodata else {}
    return [
        f"{function.symbol}: {data.hex()} at {address:#x} is not what their checker is told"
        for address, data in function.constants
        if any(told.get(address + n) != byte for n, byte in enumerate(data))
    ]


def direction(function: Function) -> list[str]:
    return [f"{function.symbol} uses the direction flag"] if "d" in function.used else []


# ------------------------------------------------------------------- results


@functools.cache
def prepared(path: pathlib.Path) -> tuple[Case, Problem]:
    """A case with its two functions, as the verifier sees them."""
    from invexalign.lift import lift  # It brings angr. Who asks about saved evidence has the functions already.

    case = load(path)
    left, right = (lift(s.binary, s.symbol, s.abi, base, case.contract) for s, base in ((case.left, 0x400000), (case.right, 0x10000000)))
    return case, case.problem(left, right)


def examine(name: str, solver: Solver, files: pathlib.Path | None = None, path: pathlib.Path | None = None, jobs: int = 2) -> dict:
    """Everything there is to show for one comparison, and whether it holds. ``path`` is another case file to judge."""
    contract, path = contracts.contract(name), path or cases.CASES / f"{name}.toml"
    case, problem = prepared(path)
    found = implied(name, problem, solver, files, jobs)
    return {"contract": contract.digest, "case": cases.sha256(path), "profile": case.contract.profile, **found}


def implied(name: str, problem: Problem, solver: Solver, files: pathlib.Path | None = None, jobs: int = 2) -> dict:
    """Whether a proof about these two functions, under this contract, shows all that the authors claim about a comparison.

    The answer has every question with what the solver says to it now, and what a proof would not show.
    """
    contract = contracts.contract(name)
    with tempfile.TemporaryDirectory(prefix="transfer-") as scratch:
        folder = files / name if files else pathlib.Path(scratch)
        folder.mkdir(parents=True, exist_ok=True)

        def ask(question: Question) -> tuple[str, dict]:
            place = folder / f"{question.name}.smt2"
            place.write_text(question.text())
            answer = solver.run_file(place, BUDGET).status
            return question.name, {
                "says": question.says.partition(": ")[2],
                "expected": question.expect,
                "answer": answer,
                "sha256": hashlib.sha256(place.read_bytes()).hexdigest(),
                **({} if answer == question.expect else {"because": question.because(solver)}),
            }

        answers = dict(in_parallel(jobs, ask, questions(contract, problem)))
    functions = [p.function for p in problem.parties]
    code = {
        "stack": [line for f in functions for line in stack_accesses(f)],
        "constants": [line for f in functions for line in constants(contract, f)],
        "direction": [line for f in functions for line in direction(f)],
    }
    lost = _lost(answers.values()) + [line for lines in code.values() for line in lines]
    return {
        "holds": not lost,
        **({"lost": lost} if lost else {}),
        "questions": answers,
        "code": {key: found or "agrees" for key, found in code.items()},
    }


def _lost(answers: Iterable[Mapping]) -> list[str]:
    """What a proof of ours would not say, in words: the inputs that it leaves out, and the results that it does not compare."""
    found = []
    for asked in answers:
        if asked["answer"] == asked["expected"]:
            continue
        no_such_input = asked["expected"] == SAT and asked["answer"] == UNSAT
        found += asked["because"] or [f"this is not so: {asked['says']}" if no_such_input else f"the solver says {asked['answer']} about this: {asked['says']}"]
    return found


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*", metavar="CASE")
    parser.add_argument("--files", type=pathlib.Path, metavar="DIR", help="keep the questions in this folder")
    parser.add_argument("--jobs", type=int, default=2)
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--check", action="store_true", help="compare with transfer.json, and change nothing")
    how.add_argument("--write", action="store_true", help="write transfer.json")
    options = parser.parse_args(arguments)
    if options.names and (options.check or options.write):
        parser.error("--check and --write are about all comparisons")
    names = options.names or contracts.names()
    solver = find_bitwuzla()
    found = {name: examine(name, solver, options.files, jobs=options.jobs) for name in names}
    problems = [f"{name}: {line}" for name in names for line in found[name].get("lost", ())]
    record = json.dumps({"schema": 1, "solver": f"bitwuzla {solver.version}", "comparisons": found}, indent=1) + "\n"
    if options.write:
        RECORD.write_text(record)
    if options.check and RECORD.read_text() != record:
        problems.append("transfer.json is out of date")
    for line in problems:
        print(f"transfer: {line}")
    print(
        f"transfer: {sum(f['holds'] for f in found.values())} of {len(found)} claims carry over, {sum(len(f['questions']) for f in found.values())} questions"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
