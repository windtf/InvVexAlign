#!/usr/bin/env python3
"""Build a finished proof a second time with the Bitwuzla library, and compare.

    python3 tools/binding/compare.py [FOLDER...] [--json FILE]    default: the proofs in proofs/

Each folder is a saved proof. Its obligations are generated from the same semantics, graph and
invariants in two ways: by the package as it is, and by a copy of the package whose terms,
reader and printer are those of the library (terms.py and smtlib.py next to this file). The
rules of the proof are the same code in both. Then every obligation is compared:

* its name, kind and expected answer, and the variables that it declares with their widths;
* the formula: the library reads our file, and the two sides are either the same term after
  its own simplification, or it proves that neither can be true without the other;
* the answers of the pinned command line program to both files;
* size, time and memory.

docs/reuse.md says what follows from it. Nothing here is part of a verdict.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import pathlib
import random
import re
import resource
import subprocess
import sys
import time
from collections.abc import Callable
from types import ModuleType
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCES = ROOT / "src" / "invexalign"
COPY = "invexalign_with_library"
#: Bits of the registers that we print in pieces.
WIDE = 256
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

import bitwuzla  # noqa: E402

from invexalign import bundle, rules, smtlib, terms  # noqa: E402
from invexalign.solver import SAT, Budget, find_bitwuzla, in_parallel  # noqa: E402
from invexalign.terms import evaluate  # noqa: E402


def with_library() -> ModuleType:
    """A second copy of the package, on the terms of the library."""
    if COPY in sys.modules:
        return sys.modules[COPY]

    def load(name: str, path: pathlib.Path, folder: pathlib.Path | None = None) -> ModuleType:
        spec = importlib.util.spec_from_file_location(name, path, submodule_search_locations=[str(folder)] if folder else None)
        assert spec and spec.loader
        module = sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    package = load(COPY, SOURCES / "__init__.py", SOURCES)
    for name in ("terms", "smtlib"):
        setattr(package, name, load(f"{COPY}.{name}", pathlib.Path(__file__).with_name(f"{name}.py")))
    return package


def module(name: str) -> ModuleType:
    with_library()
    return importlib.import_module(f"{COPY}.{name}")


def generate(folder: pathlib.Path, bundles: ModuleType, rule: ModuleType) -> tuple[list, dict[str, str], float]:
    """All obligations of a saved proof, their texts, and the processor time for both."""
    began = time.process_time()
    saved = bundles.read(folder)
    obligations = list(rule.Rules(saved.problem, saved.graph, saved.invariants).all(saved.ranks))
    texts = {o.id: o.text() for o in obligations}
    return obligations, texts, time.process_time() - began


def same_formulas(ours: str, theirs: list) -> dict[str, int]:
    """How each assertion of our file goes together with the library's: ``identical``, ``equivalent`` or ``different``.

    All assertions of a query together are usually false, and then any two such queries would count
    as equivalent. So they are compared one by one.
    """
    terms = module("terms")
    parser = bitwuzla.Parser(terms.manager, bitwuzla.Options())
    # The library reads no file with (get-value) in this mode, and that line is no part of the formula.
    parser.parse("\n".join(line for line in ours.splitlines() if not line.startswith(("(get-value", "(check-sat"))), True, False)
    consts = {native: _constant(terms, native).native for native in parser.get_declared_funs()}
    whole = [terms.simplified(terms.manager.substitute_term(a, consts)) for a in parser.bitwuzla().get_assertions()]
    if len(whole) != len(theirs):
        return {"different": 1}
    found = {"identical": 0, "equivalent": 0, "different": 0}
    for one, other in zip(whole, theirs, strict=True):
        if one is other:
            found["identical"] += 1
        else:
            apart = module("smtlib").solver([module("smtlib").Assertion(terms.ne(one, other))])
            found["equivalent" if apart.check_sat() == bitwuzla.Result.UNSAT else "different"] += 1
    return found


def _constant(terms: ModuleType, native: bitwuzla.Term) -> Any:
    """Our name for a constant. We print a wide register as its pieces, such as ``R.ymm1[31:0]``."""
    symbol = native.symbol().strip("|")
    if piece := re.fullmatch(r"(.+)\[(\d+):(\d+)\]", symbol):
        name, high, low = piece[1], int(piece[2]), int(piece[3])
        return terms.extract(high, low, terms.var(name, WIDE))
    return terms.var(symbol, terms.wrap(native).sort)


def declared(text: str) -> set[str]:
    """The declarations of a file, with the pieces of a wide register put together again."""
    lines = {line for line in text.splitlines() if line.startswith("(declare-")}
    return {re.sub(r"\|(.+)\[\d+:\d+\]\| \(_ BitVec \d+\)", rf"\1 (_ BitVec {WIDE})", line) for line in lines}


def compare(folder: pathlib.Path, jobs: int = 3, answers: bool = True) -> dict:
    """The two ways for one proof, with or without asking the command line program about both."""
    ours, our_texts, our_time = generate(folder, bundle, rules)
    theirs, their_texts, their_time = generate(folder, module("bundle"), module("rules"))
    facts = [(o.id, o.kind, o.expect) for o in ours]
    formulas = {"identical": 0, "equivalent": 0, "different": 0}
    fewer, unlike = [], []
    for one, other in zip(ours, theirs, strict=True):
        for how, count in same_formulas(our_texts[one.id], [a.term for a in other.assertions]).items():
            formulas[how] += count
        here, there = declared(our_texts[one.id]), declared(their_texts[other.id])
        fewer += [one.id] * (there < here)
        unlike += [one.id] * (not there <= here)
    record = {
        "proof": json.loads((folder / "case.json").read_text())["name"],
        "obligations": len(ours),
        "same names, kinds and expected answers": facts == [(o.id, o.kind, o.expect) for o in theirs],
        "assertions": formulas,
        "with other variables": unlike,
        "without variables that its simplifier removes": fewer,
        "generation, processor seconds": {"ours": round(our_time, 2), "theirs": round(their_time, 2)},
        "bytes": {"ours": sum(map(len, our_texts.values())), "theirs": sum(map(len, their_texts.values()))},
        "digest": {"ours": digest(our_texts), "theirs": digest(their_texts)},
    }
    if answers:
        solver, found = find_bitwuzla(), {}
        for name, texts in (("ours", our_texts), ("theirs", their_texts)):
            found[name] = in_parallel(jobs, lambda text: solver.run_text(text, Budget()), list(texts.values()))
        record["same answers, all as expected"] = all([a.status for a in given] == [o.expect for o in ours] for given in found.values())
        record["solver seconds"] = {name: round(sum(a.seconds for a in given), 2) for name, given in found.items()}
    return record


def exercises() -> dict:
    """What a proof may contain, one thing at a time, by both ways."""
    return {"operators": operators(), "heap step of the brief": heap_step(), "deep store chain": deep_chain(), "input that is not a query": malformed()}


def operators(rounds: int = 40) -> dict:
    """Every operator on random and extreme constants: our evaluation next to the library's simplifier."""
    theirs, draw = module("terms"), random.Random(1)
    binary = "add sub mul udiv urem sdiv srem bvand bvor bvxor shl lshr ashr rotate_left rotate_right eq ne ult ule slt sle concat".split()
    checked, wrong = 0, []
    for width in (8, 16, 32, 64):
        corners = [0, 1, width - 1, width, 2 ** (width - 1), 2**width - 1]
        for _ in range(rounds):
            a, b = (draw.choice(corners) if draw.random() < 0.5 else draw.getrandbits(width) for _ in range(2))
            low_ = draw.randrange(width)
            high = draw.randrange(low_, width)
            uses: dict[str, Callable[[ModuleType, Any, Any], Any]] = {name: lambda t, x, y, name=name: getattr(t, name)(x, y) for name in binary}
            uses |= {
                "bvnot": lambda t, x, y: t.bvnot(x),
                "neg": lambda t, x, y: t.neg(x),
                "extract": lambda t, x, y, high=high, low_=low_: t.extract(high, low_, x),
                "zext": lambda t, x, y, width=width: t.zext(x, 2 * width),
                "sext": lambda t, x, y, width=width: t.sext(x, width + 7),
                "ite": lambda t, x, y: t.ite(t.ult(x, y), x, y),
            }
            for name, use in uses.items():
                ours = evaluate(use(terms, terms.var("a", width), terms.var("b", width)), {"a": a, "b": b})
                found = use(theirs, theirs.bv(a, width), theirs.bv(b, width)).value
                checked += 1
                wrong += [f"{name} on {a:#x} and {b:#x} with {width} bits"] * (ours != found)
    return {"kinds": len(uses), "checked": checked, "differ": wrong}


def heap_step() -> dict:
    """Two 32-bit stores against one of 64 bits, with the right and with the wrong mask."""
    found = {}
    for name in ("memory-step", "memory-step-mutant"):
        parser = bitwuzla.Parser(bitwuzla.TermManager(), module("smtlib").options())
        text = (ROOT / "smt" / f"{name}.smt2").read_text()
        parser.parse(text, True, False)
        library = parser.bitwuzla()
        answer = str(library.check_sat()).lower()
        command_line = find_bitwuzla().run_text(text, Budget()).status
        found[name] = {"library": answer, "command line": command_line}
        if answer == SAT:
            true = [library.get_value(a).is_true() for a in library.get_assertions()]
            found[name]["its model satisfies every assertion"] = all(true)
    return found


def deep_chain(length: int = 3000) -> dict:
    """One store on top of another, as in tests/test_smtlib.py: build, print and read."""
    found: dict = {"length": length}
    for which, t, s in (("ours", terms, smtlib), ("theirs", module("terms"), module("smtlib"))):
        began = time.process_time()
        heap = t.var("H", t.HEAP)
        for i in range(length):
            heap = t.store(heap, t.bv(i, 64), t.bv(i & 0xFF, 8))
        text = s.script([s.Assertion(t.eq(t.select(heap, t.var("a", 64)), t.bv(0, 8)))])
        if which == "ours":
            smtlib.read_script(text)
        else:
            bitwuzla.Parser(bitwuzla.TermManager(), bitwuzla.Options()).parse(text, True, False)
        found[which] = {"processor seconds": round(time.process_time() - began, 2), "bytes": len(text)}
    return found


#: Text that no saved proof may contain. Our reader has to refuse all of it.
NOT_A_QUERY = {
    "a quantifier": "(set-logic QF_BV)(declare-const z (_ BitVec 8))(assert (forall ((q (_ BitVec 8))) (= q z)))(check-sat)",
    "two questions": "(set-logic QF_BV)(assert true)(check-sat)(check-sat)",
    "no question": "(set-logic QF_BV)(assert false)",
    "anything after the end": "(set-logic QF_BV)(assert false)(check-sat)(exit)(garbage",
    "a solver option": "(set-option :rewrite-level 0)(set-logic QF_BV)(assert false)(check-sat)",
    "an assumption in the question": "(set-logic QF_BV)(declare-const p Bool)(check-sat-assuming (p))",
    "integers": "(set-logic QF_BV)(declare-const i Int)(assert (= i 0))(check-sat)",
    "another logic": "(set-logic ALL)(assert false)(check-sat)",
    "a heap under a logic without one": "(set-logic QF_BV)(declare-const h (Array (_ BitVec 64) (_ BitVec 8)))(assert (= h h))(check-sat)",
    "other widths": "(set-logic QF_BV)(assert (= #x05 #x0005))(check-sat)",
    "a name declared twice": "(set-logic QF_BV)(declare-const z Bool)(declare-const z Bool)(check-sat)",
    "a missing bracket": "(set-logic QF_BV)(assert true",
}


def malformed() -> dict:
    accepted = []
    for name, text in NOT_A_QUERY.items():
        try:
            bitwuzla.Parser(bitwuzla.TermManager(), bitwuzla.Options()).parse(text, True, False)
        except bitwuzla.BitwuzlaException:
            continue
        accepted.append(name)
    ours = []
    for name, text in NOT_A_QUERY.items():
        try:
            smtlib.read_script(text)
        except smtlib.SyntaxProblem:
            continue
        ours.append(name)
    return {"tried": len(NOT_A_QUERY), "accepted by the library": accepted, "accepted by our reader": ours}


def digest(texts: dict[str, str]) -> str:
    return hashlib.sha256("".join(f"{name}\n{texts[name]}" for name in sorted(texts)).encode()).hexdigest()


def alone(folder: pathlib.Path, which: str) -> dict:
    """The digest of all texts from one way in a process of its own, with its peak memory."""
    done = subprocess.run([sys.executable, __file__, "--one", which, str(folder)], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folders", nargs="*", type=pathlib.Path)
    parser.add_argument("--json", type=pathlib.Path, metavar="FILE")
    parser.add_argument("--one", choices=("ours", "theirs"), help=argparse.SUPPRESS)
    options = parser.parse_args()
    folders = options.folders or sorted(p.parent for p in (ROOT / "proofs").glob("*/manifest.json"))
    if options.one:
        which = (bundle, rules) if options.one == "ours" else (module("bundle"), module("rules"))
        _, texts, seconds = generate(folders[0], *which)
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print(json.dumps({"digest": digest(texts), "seconds": round(seconds, 2), "peak memory MB": peak // 1024}))
        return 0
    found = []
    for folder in folders:
        record = compare(folder)
        fresh = {which: alone(folder, which) for which in ("ours", "theirs")}
        record["the same text in a new process"] = {which: fresh[which]["digest"] == record["digest"][which] for which in fresh}
        record["peak memory MB"] = {which: fresh[which]["peak memory MB"] for which in fresh}
        found.append(record)
        print(json.dumps(record, indent=1))
    tried = exercises()
    print(json.dumps(tried, indent=1))
    if options.json:
        version = importlib.metadata.version("bitwuzla")
        options.json.write_text(json.dumps({"library": f"bitwuzla {version}", "proofs": found, "exercises": tried}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
