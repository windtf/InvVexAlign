"""T11 and T12: what is written can be read back, and nothing else can."""

import pathlib
import random

import pytest

from invexalign import terms as t
from invexalign.smtlib import Assertion, SyntaxProblem, logic_of, parse, read_script, script, value_of
from invexalign.solver import SAT, UNSAT, Budget

SMT = pathlib.Path(__file__).resolve().parents[1] / "smt"


@pytest.mark.parametrize(("name", "status"), [("memory-step", UNSAT), ("memory-step-mutant", SAT)])
def test_the_briefs_memory_queries(bitwuzla, name, status):
    """Appendix A of the brief, exactly as printed there."""
    assert bitwuzla.run_file(SMT / f"{name}.smt2", Budget()).status == status


def random_terms(seed):
    draw = random.Random(seed)
    heap, address = t.var("L.public", t.HEAP), t.var("odd name", 64)
    pool = [t.var("x", 32), t.var("y", 32), t.bv(0x80000000, 32), t.low(address, 32), t.read(heap, address, 4)]
    for _ in range(25):
        a, b = draw.choice(pool), draw.choice(pool)
        operator = draw.choice([t.add, t.sub, t.mul, t.udiv, t.srem, t.bvxor, t.shl, t.ashr])
        term = operator(a, b)
        if draw.random() < 0.3:
            term = t.ite(draw.choice([t.ult, t.sle, t.eq])(a, b), term, t.bvnot(a))
        if draw.random() < 0.2:
            heap = t.write(heap, t.add(address, t.zext(a, 64)), term)
            term = t.read(heap, t.sext(b, 64), 4)
        pool.append(term)
    return [Assertion(t.ne(pool[-1], pool[-2]), "a note"), Assertion(t.slt(pool[-3], pool[-4]))]


@pytest.mark.parametrize("seed", range(20))
def test_reading_back_gives_the_same_terms(seed):
    query = random_terms(seed)
    text = script(query, comments=["title"], want=[t.var("x", 32)])
    back = read_script(text)
    assert [a.term for a in query] == back.assertions
    assert back.want == [t.var("x", 32)]
    assert back.logic == logic_of(*(a.term for a in query))


def test_shared_subterms_are_printed_once():
    x = t.var("x", 64)
    for _ in range(60):
        x = t.mul(x, x)
    text = script([Assertion(t.eq(x, t.bv(1, 64)))])
    assert text.count("bvmul") == 60


def test_long_store_chains_do_not_exhaust_the_stack():
    heap = t.var("H", t.HEAP)
    for i in range(3000):
        heap = t.store(heap, t.bv(i, 64), t.bv(i & 0xFF, 8))
    query = [Assertion(t.eq(t.select(heap, t.var("a", 64)), t.bv(0, 8)))]
    assert read_script(script(query)).assertions == [query[0].term]


MALFORMED = {
    "an integer": "(set-logic QF_BV)(declare-const x Int)(check-sat)",
    "a real": "(set-logic QF_BV)(declare-const x Real)(check-sat)",
    "another logic": "(set-logic QF_LIA)(check-sat)",
    "a quantifier": "(set-logic QF_BV)(assert (forall ((x Bool)) x))(check-sat)",
    "an uninterpreted function": "(set-logic QF_BV)(declare-fun f ((_ BitVec 8)) Bool)(check-sat)",
    "a conversion": "(set-logic QF_BV)(assert (= (bv2nat #x01) (bv2nat #x01)))(check-sat)",
    "two questions": "(set-logic QF_BV)(check-sat)(check-sat)",
    "no question": "(set-logic QF_BV)",
    "no logic": "(check-sat)",
    "an undeclared name": "(set-logic QF_BV)(assert y)(check-sat)",
    "a name declared twice": "(set-logic QF_BV)(declare-const x Bool)(declare-const x Bool)(check-sat)",
    "a heap in QF_BV": "(set-logic QF_BV)(declare-const h (Array (_ BitVec 64) (_ BitVec 8)))(check-sat)",
    "a heap of words": "(set-logic QF_ABV)(declare-const h (Array (_ BitVec 64) (_ BitVec 32)))(check-sat)",
    "a missing parenthesis": "(set-logic QF_BV)(check-sat",
    "an extra parenthesis": "(set-logic QF_BV)(check-sat))",
    "mixed widths": "(set-logic QF_BV)(assert (= #b1 #b10))(check-sat)",
    "too few arguments": "(set-logic QF_BV)(assert (bvadd #b1))(check-sat)",
    "an asserted number": "(set-logic QF_BV)(assert (bvadd #b1 #b1))(check-sat)",
    "bits out of range": "(set-logic QF_BV)(assert (= ((_ extract 9 0) #x00) #x00))(check-sat)",
    "an assumption after the question": "(set-logic QF_BV)(check-sat)(assert false)",
}


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_malformed_queries_are_refused(text):
    with pytest.raises(SyntaxProblem):
        read_script(text)


def test_model_values():
    assert [value_of(parse(text)[0]) for text in ("#b101", "#xff", "true", "(_ bv12 64)")] == [5, 255, True, 12]
    with pytest.raises(SyntaxProblem):
        value_of("(- 1)")
