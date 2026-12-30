"""What the 16 runs of `s351-gcc` are, and that there is no other.

The contract allows the counts 0 to 15, and each of them sends both functions along one path from entry to return. The proof is not an
induction. Its graph has one edge for each count, and an edge holds the two complete paths. So 16 is the number of runs, and says
nothing about how often a loop goes round. With a count of 15 the scalar loop does so 23 times.
"""

import functools
import json
import pathlib
import re
from collections import Counter

import candidate
import contracts
import history
import pytest
import series

from invexalign import case as cases
from invexalign.graph import END, START, Edge, graph_checks, make_graph
from invexalign.lift import IMAGE_BASES, lift_symbol, open_binary
from invexalign.rules import Rules
from invexalign.solver import SAT, UNSAT, Budget, in_parallel
from invexalign.terms import var
from invexalign.traces import Sample, observe

CASE = pathlib.Path(__file__).resolve().parents[1] / "parity" / "cases" / "s351-gcc.toml"
COUNTS = range(16)
#: The loops of the scalar function and of the one with vectors.
SCALAR, VECTOR = "+0x22", "+0x5d"


def rounds(count):
    """How often the loop in clean.c goes round: `for (int i = 0; i < count*8-5; i+=5)`."""
    return len(range(0, 8 * count - 5, 5))


@functools.cache
def problem():
    case = cases.load(CASE)
    sides = zip((case.left, case.right), IMAGE_BASES, strict=True)
    return case.problem(*(lift_symbol(open_binary(side.binary, side.abi, base), side.symbol, side.abi, case.contract) for side, base in sides))


@functools.cache
def edge(count):
    """The complete runs of both functions for one count. The numbers in the arrays do not matter for the path."""
    pair = observe(problem(), Sample(f"count {count}", "test", {"Rdi": count, "Rsi": 0, "Rdx": 0, "Rcx": 0}, seed=count), 10_000)
    return Edge(*pair.paths)


@functools.cache
def questions(counts):
    """What the checker asks to be sure that a graph with the edges of some counts leaves out no run."""
    return list(Rules(problem(), make_graph(map(edge, counts)), {}).coverage(START))


def complaints(edges):
    left, right = (party.function for party in problem().parties)
    return [problem for found in graph_checks(make_graph(edges), left, right).values() for problem in found]


def test_each_count_has_a_run_of_its_own():
    assert [rounds(count) for count in (0, 1, 2, 14, 15)] == [0, 1, 3, 22, 23]
    assert list(range(0, 8 * 15 - 5, 5))[-1] == 110
    assert len({edge(count) for count in COUNTS}) == 16
    for count in COUNTS:
        assert (edge(count).source, edge(count).target) == (START, END)
        assert Counter(edge(count).left)[SCALAR] == rounds(count)
        assert Counter(edge(count).right)[VECTOR] == rounds(count) // 4  # it does four rounds at once, and the rest one by one
    assert complaints(map(edge, COUNTS)) == []


def test_the_page_has_the_right_table():
    rows = re.findall(r"^\| (?:Count|Rounds)[^|]*\| (.*) \|$", (CASE.parents[1] / "README.md").read_text(), re.MULTILINE)
    counts, scalar, vector = (row.split(" | ") for row in rows)
    assert [int(rows) for rows in scalar] == [rounds(int(count)) for count in counts]
    assert vector[0] == "0"
    assert [tuple(map(int, text.split(" + "))) for text in vector[1:]] == [divmod(rounds(int(count)), 4) for count in counts[1:]]


def test_no_other_run_is_possible(bitwuzla):
    answers = in_parallel(4, lambda question: bitwuzla.run_text(question.text(), Budget()).status, questions(tuple(COUNTS)))
    assert len(answers) > 90
    assert set(answers) == {UNSAT}


@pytest.mark.parametrize("missing", COUNTS)
def test_a_missing_run_is_noticed(missing, bitwuzla):
    """Without the edge of one count the checker asks something else, and the answer is that count."""
    known = {question.text() for question in questions(tuple(COUNTS))}
    new = [question for question in questions(tuple(count for count in COUNTS if count != missing)) if question.text() not in known]
    answers = [bitwuzla.check(question.assertions, Budget(), want=(var("Rdi", 64),)) for question in new]
    assert [answer.values for answer in answers if answer.status == SAT] == [(missing,)]
    assert {answer.status for answer in answers} <= {SAT, UNSAT}


def test_the_longest_run_cannot_lose_its_last_step(bitwuzla):
    """If it ends before the functions return, the checker asks where they go from there, and there is an answer."""
    whole, others = edge(15), [edge(count) for count in COUNTS if count != 15]
    short = Edge(whole.left[:-1], whole.right[:-1])
    asked = Rules(problem(), make_graph([*others, short]), {short.target: ()}).coverage(short.target)
    assert SAT in {bitwuzla.check(question.assertions, Budget()).status for question in asked}
    # A graph may not jump over a block, either.
    assert complaints([*others, Edge(whole.left[:-2] + whole.left[-1:], whole.right)])


def test_the_longest_run_cannot_lose_the_last_round_of_its_loop(bitwuzla):
    """Both paths still exist then, but not for the same count."""
    whole, others = edge(15), [edge(count) for count in COUNTS if count != 15]
    last = max(n for n, block in enumerate(whole.left) if block == SCALAR)
    short = Edge(whole.left[:last] + whole.left[last + 1 :], whole.right)
    assert complaints([*others, short]) == []
    known = {question.text() for question in questions(tuple(COUNTS))}
    asked = [question for question in Rules(problem(), make_graph([*others, short]), {}).coverage(START) if question.text() not in known]
    answers = [bitwuzla.check(question.assertions, Budget(), want=(var("Rdi", 64),)) for question in asked]
    assert [answer.values for answer in answers if answer.status == SAT] == [(15,)]


def test_it_has_run_for_the_record_like_all_others():
    """The limits were frozen before the first run, and they are the same for everyone. Only this comparison may stay undecided, and it did not need to."""
    standing = candidate.standing(only=["s351-gcc"])
    frozen, ledger = series.frozen(standing["series"]), history.gather(standing["series"]).ledger
    runs = {row["comparison"]: row for row in ledger["attempts"]}
    assert len(ledger["attempts"]) == len(runs) == len(contracts.names()) + len(contracts.variants())
    # The first budget of the plan was enough each time, and no comparison has a budget or a command of its own.
    assert {row["budget"] for row in runs.values()} == {frozen["plan"]["order"][0]}
    assert not {"budget", "command", "limits"} & {key for entry in frozen["comparisons"].values() for key in entry}
    [mine] = standing["attempts"]
    assert (mine["state"], mine["verdict"], standing["decisions"]["s351-gcc"]["counts"]) == ("finished", "EQUIVALENT", mine["attempt"])
    cases = json.loads((CASE.parents[1] / "manifest.json").read_text())["cases"]
    assert [name for name, case in cases.items() if not case["required"]] == ["s351-gcc"]
