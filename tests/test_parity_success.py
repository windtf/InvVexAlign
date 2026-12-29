"""A log of the authors' checker is a proof only if it shows every step, along the two programs, of the theorem that was asked for."""

import lzma
import re

import checker
import contracts
import importer
import pytest
import success

PACKS = {name: next(checker.PACKS.glob(f"*-{name}-main.tar.xz")) for name in contracts.SEED["examples"]}
LOGS = {name: lzma.decompress(checker.unpack(pack.read_bytes())["stdout.xz"]).decode() for name, pack in PACKS.items()}
LOG = LOGS["paper_example"]
#: The search with every answer of the solver, and the alignment that it ended with.
TRACE, FINAL = LOG[: LOG.rindex(success.DONE)], LOG[LOG.rindex(success.DONE) :]
SETTINGS = contracts.settings(contracts.reference_command("paper_example"))


def judged(log, settings=None):
    """All that is asked of a log."""
    rows = log.splitlines()
    facts, proof = importer.read_log(rows), success.read(rows)
    success.check(proof)
    success.through(proof, facts["left"], facts["right"])
    success.about(proof, settings or SETTINGS)
    return success.counts(proof)


def changed(text, was, now, times=1):
    assert text.count(was) >= 1, was
    return text.replace(was, now, times)


@pytest.mark.parametrize("name", LOGS)
def test_the_real_logs_show_every_step(name):
    found = judged(LOGS[name], contracts.settings(contracts.reference_command(name)))
    assert found["steps"] == found["shown"] >= 128
    assert found["nodes on a loop"] >= 1


# ---------------------------------------------------------- the answers in the trace

#: One question of the last round, from the node of the loop back to it, with the fact and the answer.
EDGE = "[verify_paa] received callback edge=(3, 4) -> (3, 4) ; 3 3  ; 4 "
*_, QUESTION = re.findall(rf"{re.escape(EDGE)}\n +conjunct \d+: \(t/r agree on memory\)\n.*\n", TRACE)
YES = "verified= 1 error=0 ceg=0"
OPEN = r"nothing shows that \(3, 4\) leads to \(3, 4\) with '\(t/r agree on memory\)', and 0 more steps are open"


def answered(was, now):
    """The log with this question put or answered in another way, every time that the last round asks it."""
    return TRACE.replace(QUESTION, changed(QUESTION, was, now)) + FINAL


@pytest.mark.parametrize("answer", ["verified= 0 error=0 ceg=1", "verified= 0 error=0 ceg=0", "verified= 1 error=1 ceg=0", "verified= 1 error=0 ceg=1", ""])
def test_a_step_without_a_yes_is_open(answer):
    with pytest.raises(success.Incomplete, match=OPEN):
        judged(answered(YES, answer))


def test_an_answer_about_another_way_or_another_fact_does_not_help():
    for was, now in ((QUESTION, ""), (EDGE, EDGE + "4 "), ("agree on memory", "agree on no memory")):
        with pytest.raises(success.Incomplete, match=OPEN):
            judged(answered(was, now))


def test_answers_from_before_the_last_attempt_do_not_count():
    """The tool tries one alignment after the other. A new attempt starts from nothing."""
    with pytest.raises(success.Incomplete, match=r"nothing shows that .* and 127 more steps are open"):
        judged(f"{TRACE}[test_alignment_predicate] Trying alignment predicate another\n{FINAL}")
    with pytest.raises(success.Incomplete, match="it shows no finished proof"):
        judged(f"{LOG}\n[test_alignment_predicate] Trying alignment predicate another\nEquivalent: yes\n")


def test_an_answer_counts_only_for_what_was_known_when_it_was_given():
    """A fact that is gone may have been the reason for the answers about all that follows from its node."""
    gone = "[verify_paa] removing conjuncts from state (3, 4)\n"
    assert judged(TRACE + gone + FINAL)["shown"] == 128
    with pytest.raises(success.Incomplete, match=r"nothing shows that \(3, 4\) leads to .* and 42 more steps are open"):
        judged(f"{TRACE}{gone}[verify_paa] removing conjunct 7: %rax = 0\n{FINAL}")


def test_steps_that_their_tool_goes_on_without_are_counted_by_the_reason():
    """An error of the solver, and a fact in the place of a failed one, do not stop their tool. Nobody has shown these steps."""

    def shown(log):
        found = judged(log)
        return found["steps"], found["shown"], found["solver error, ignored"], found["taken over from a failed fact"]

    assert shown(TRACE + FINAL) == (128, 128, 0, 0)
    assert shown(answered(YES, "verified= 0 error=1 ceg=0")) == (128, 127, 1, 0)
    taken = "[verify_paa] removing conjuncts from state (3, 4)\n[verify_paa] removing conjunct 7: gone\n[verify_paa]     replacing with (t/r agree on memory)\n"
    start = "[verify_paa] starting fixpoint iteration; round=0\n"
    assert TRACE.count(start) >= 1
    first = TRACE.rindex("[test_alignment_predicate]")
    early = TRACE.index(start, first)
    assert shown(TRACE[:early] + taken + answered(QUESTION, "")[early:]) == (128, 127, 0, 1)
    # A fact that took a place at another node is another fact.
    with pytest.raises(success.Incomplete, match=OPEN):
        judged(TRACE[:early] + taken.replace("(3, 4)", "(5, 6)") + answered(QUESTION, "")[early:])


# ------------------------------------------------------------------- the alignment

LOOP = FINAL[FINAL.index("STATE (3, 4)") : FINAL.index("STATE (5, 6)")]
FACTS = "".join(f"{row}\n" for row in LOOP.splitlines()[1:] if " via target:" not in row)
LEAVE = "".join(f"{row}\n" for row in LOOP.splitlines() if " via target:" in row)
ENTER = "    to (3, 4) via target: 0  1  2  rewrite: 0  1  3  \n", "    to (3, 4) via target: 0  1  2  3  rewrite: 0  1  2  3  \n"


@pytest.mark.parametrize(
    "final, reason",
    [
        ("\n".join(row for row in FINAL.splitlines() if " via target:" not in row), "its proof has no edges"),
        (changed(FINAL, LOOP, ""), r"its proof does not say what holds at \(3, 4\)"),
        (changed(FINAL, FACTS, ""), r"its proof has no facts at \(3, 4\)"),
        (changed(FINAL, "STATE FAIL\n    false", "STATE FAIL\n    no signals"), "the wrong facts at the entry, or where a path of only one program ends"),
        (changed(FINAL, LEAVE, ""), "its proof has 2 exits"),
        (changed(changed(FINAL, ENTER[0], ""), ENTER[1], ""), r"no way leads to \(3, 4\) in its proof"),
    ],
    ids=["no edges", "no node", "no facts", "no failure", "two exits", "no way"],
)
def test_an_alignment_with_a_part_missing_is_not_complete(final, reason):
    with pytest.raises(success.Incomplete, match=reason):
        judged(TRACE + final)


# ----------------------------------------------------------------- the two programs


def listings(name="paper_example"):
    facts = importer.read_log(LOGS[name].splitlines())
    return facts["left"], facts["right"]


def test_blocks_have_the_numbers_that_their_tool_gives_them():
    left, right = listings()
    assert success.flow(left) == [{1}, {2, 4}, {3}, {3, 4}, {5}, set()]
    assert success.flow(right) == [{1}, {2, 3}, {3}, {4, 5}, {4, 5}, {6}, set()]
    straight = [".f:", "addq $0x1, %rdi", "retq"]
    assert success.flow(straight) == [{1}, {2}, set()]
    assert success.flow([".f:", "jmpq .L_2", ".L_1:", "retq", ".L_2:", "jmpq .L_1"]) == [{1}, {3}, {4}, {2}, set()]
    assert [success.has_loop(success.flow(code)) for code in (left, right, straight)] == [True, True, False]


def test_every_edge_leads_through_the_two_programs():
    proof = success.read(LOG.splitlines())
    left, right = listings()
    success.through(proof, left, right)
    with pytest.raises(success.Incomplete, match=r"no way through the left program leads from \(0, 0\) to \(3, 4\) along 0 1 2"):
        success.through(proof, right, right)
    with pytest.raises(success.Incomplete, match=r"no way through the right program leads from \(0, 0\) to \(3, 4\) along 0 1 3"):
        success.through(proof, left, left)
    with pytest.raises(success.Incomplete, match="no way through the left program"):
        success.through(proof, *listings("aplas17"))


def test_programs_with_a_loop_need_a_proof_with_one():
    proof = success.read(LOG.splitlines())
    proof.edges = [edge for edge in proof.edges if edge[:2] != ("(3, 4)", "(3, 4)")]
    success.check(proof)
    with pytest.raises(success.Incomplete, match="both programs have a loop, and its proof has none"):
        success.through(proof, *listings())


# ---------------------------------------------------------------------- the theorem

ASSUMED = "(t_%rsi<268435455&t_%rdi<1152921504606846975)"
ENTRY = FINAL[: FINAL.index("    to ")]
EXIT = FINAL[FINAL.index("STATE (5, 6)") :]


@pytest.mark.parametrize(
    "was, now, reason",
    [
        ("{ %rsi %rdi ", "{ %rsi %rdi %rdx ", r"at \(0, 0\) its proof has other registers than --def_in"),
        ("{ %rsi %rdi ", "{ %rsi ", r"at \(0, 0\) its proof has other registers than --def_in"),
        (ASSUMED, ASSUMED.replace("268435455", "1"), "its proof does not start from the assumption t_%rsi<268435455&"),
        (ASSUMED, f"{ASSUMED} ^ \n    (t_%rsi=0)", r"at \(0, 0\) its proof has other facts than the command asks for: .*t_%rsi=0"),
        ("(t/r agree on memory) ^ \n", "", r"at \(0, 0\) its proof has other facts"),
    ],
    ids=["one register more", "one register less", "a narrower range", "one more assumption", "memory not equal"],
)
def test_a_proof_starts_from_what_the_command_allows(was, now, reason):
    with pytest.raises(success.Incomplete, match=reason):
        judged(TRACE + changed(FINAL, ENTRY, changed(ENTRY, was, now)))


@pytest.mark.parametrize(
    "was, now",
    [("    (t/r agree on memory) ^ \n", ""), (" ^ \n    no signals", "")],
    ids=["memory", "signals"],
)
def test_a_proof_ends_with_all_that_the_command_asks_for(was, now):
    """Fewer facts at the exit need fewer answers, so the proof is complete. It is one of a weaker theorem."""
    weaker = TRACE + changed(FINAL, EXIT, EXIT.replace(was, now))
    success.check(success.read(weaker.splitlines()))
    with pytest.raises(success.Incomplete, match=r"at \(5, 6\) its proof has other facts than the command asks for"):
        judged(weaker)


def test_the_outputs_of_the_command_are_the_ones_that_were_compared():
    with pytest.raises(success.Incomplete, match=r"at \(5, 6\) its proof has other registers than --live_out"):
        judged(LOG, SETTINGS | {"--live_out": frozenset({"%rax"})})
