"""R11 of the second review: two runs on the processor that contradict each other.

The native engine runs a function once at full speed, and then again while it watches every load and store. If two
such runs of one function from one state do not agree, one of them is wrong, and nobody knows which. The reviewed code
took that for a run that nobody could watch, went on with the first result, and called the difference confirmed.

Every test here runs the machine code for real, and shows first that all is well without a fault. Then it changes one
observation on its way to the code that has to compare it. Each number R11.1 to R11.6 is a row of the review.
"""

import dataclasses
import functools
import json
import os
import shutil
import signal

import evidence
import oracle
import pytest
import transfer
from records import ROOT, digest, ran
from test_replay import control

import cases
from invexalign import native, tracing
from invexalign.case import load
from invexalign.confirm import AGREES, DISAGREES, SIDES, doubt, unwatched
from invexalign.engines import replay_on
from invexalign.lift import IMAGE_BASES, lift_symbol, open_binary
from invexalign.run import run
from invexalign.solver import find_bitwuzla
from invexalign.traces import FOUND, Sample, compare, observe
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED

pytest_plugins = ["telling"]
pytestmark = pytest.mark.skipif(oracle.runner("x86_64") != [], reason="this needs an x86-64 processor")
HERE = ROOT / "tests" / "contradiction"
#: What none of the faults touches, and what the tests are about.
FIXED = "both programs, the case file, the input, the lifted functions, what the processor really did, the code that compares and decides"
ABOUT = ("fixtures/build/x86_64/unseen.so", "tests/contradiction/next-number.toml")
EVIDENCE = {name: digest(ROOT / name) for name in (*ABOUT, "tests/contradiction/same-word.toml")}
#: Where the word is, what it holds, and what stands after it in the case that has two.
PLACE, WORD, AFTER = 0x10000, 0x04030201, 0x08070605
SIDE = pytest.mark.parametrize("side", SIDES)
#: The independent engines, in both orders, and with the lifted code as a third one that is not independent.
ORDERS = {
    "native alone": ("native",),
    "Unicorn first": ("unicorn", "native"),
    "native first": ("native", "unicorn"),
    "lifted code first": ("lifted", "unicorn", "native"),
    "lifted code last": ("native", "unicorn", "lifted"),
}


LANES = {
    name: digest(ROOT / name)
    for name in ("parity/cases/s000-gcc-wrong-lane.toml", "parity/binaries/tsvc-gcc-O1", "parity/binaries/mutants/s000-gcc-wrong-lane")
}


@functools.cache
def pair(name):
    """A case of this folder, and its two functions as the lifter reads them."""
    case = load(HERE / f"{name}.toml")
    sides = zip((case.left, case.right), IMAGE_BASES, strict=True)
    return case, case.problem(*(lift_symbol(open_binary(side.binary, side.abi, base), side.symbol, side.abi) for side, base in sides))


@functools.cache
def lanes():
    """``s000-gcc`` and its mutant with a wrong lane. Both store to memory."""
    return transfer.prepared(cases.CASES / "s000-gcc-wrong-lane.toml")


def one(name="next-number"):
    contents = WORD.to_bytes(4, "little") + (b"" if name == "next-number" else AFTER.to_bytes(4, "little"))
    return Sample("one", FOUND, {"P": PLACE}, {"word": contents}, seed="unseen")


def judged(case, problem, sample, engines):
    """Both functions on some engines, for one input, and why this does not confirm that they differ, if it does not."""
    found = replay_on(engines, (case.left.binary, case.right.binary))(problem, sample)
    mismatch = compare(problem, observe(problem, sample, 1000))
    return found, mismatch, doubt(problem, sample, mismatch, found) if mismatch else None


def told(replays):
    """What a reviewer wants to see of each replay. A list of accesses is only counted."""
    return [
        {
            "engine": replay.engine,
            "side": replay.side,
            "result": replay.result,
            "said": replay.detail,
            "independent": replay.independent,
            "accesses listed": None if replay.record.get("accesses") is None else len(replay.record["accesses"]),
            "conflict": replay.record.get("conflict"),
        }
        for replay in replays
    ]


def by(replays, engine):
    """The two replays of one engine."""
    return {replay.side: replay for replay in replays if replay.engine == engine}


def side_of(problem, start):
    return next(side for side, party in zip(SIDES, problem.parties, strict=True) if party.function.address == start)


@pytest.fixture
def after_watching(monkeypatch):
    """Changes what a watched run says when it has ended. It has really run, and the code that compares it is the real one."""

    def begin(problem, side, change, only=lambda registers: True, ended=0):
        original, changed, untouched = tracing.follow, [], []

        def contradicting(isa, areas, registers, start, stop, **options):
            end, steps = original(isa, areas, registers, start, stop, **options)
            here = side_of(problem, start)
            if here != side or not only(registers):
                untouched.append(here)
                return end, steps
            other = change(end)
            assert other != end and end.signal == ended
            changed.append({"side": here, "process": os.getpid(), "was": shown(end, other), "is": shown(other, end)})
            return other, steps

        monkeypatch.setattr(tracing, "follow", contradicting)
        return changed, untouched

    return begin


def shown(run, other):
    """Where one end of a run is not like another one."""
    registers = {name: hex(value) for name, value in run.registers.items() if other.registers.get(name) != value}
    memory = {hex(at): hex(byte) for at, byte in run.changed.items() if other.changed.get(at) != byte}
    return {"signal": run.signal, "registers": registers, "memory": memory}


def another_result(end):
    """The change of the review: one bit of what the function returned."""
    return dataclasses.replace(end, registers={**end.registers, "rax": end.registers["rax"] ^ 1})


@functools.cache
def verified(name, engines=("lifted", "native")):
    """The whole tool, without any fault."""
    return run(load(HERE / f"{name}.toml"), find_bitwuzla(), jobs=2, engines=engines)


# --------------------------------------------------------------------- R11.1


def test_r11_1_a_real_difference_is_confirmed(tell):
    case, problem = pair("next-number")
    found, mismatch, doubts = judged(case, problem, one(), ("native",))
    difference = [mismatch.what, hex(mismatch.left), hex(mismatch.right)]
    tell(row="R11.1", changed="nothing", fixed=FIXED, expected="both sides agree with the lifted code, and nothing is open", control="this test")
    tell(reached={"replays": told(found), "first difference": difference, "doubt": doubts, "still open": unwatched(found)}, evidence=EVIDENCE)
    assert [(r.side, r.result, r.independent) for r in found] == [("left", AGREES, True), ("right", AGREES, True)]
    assert all(r.record["accesses"][0] == f"load 4 {PLACE:#x}" and len(r.record["accesses"]) == 2 for r in found)
    assert difference == ["return value", hex(WORD), hex(WORD + 1)]
    assert (doubts, unwatched(found)) == ("", [])


def test_r11_1_the_command_calls_it_different(tell, accepted):
    folder, made = accepted
    saved = json.loads((folder / "counterexample.json").read_text())
    ran_on = [[r["engine"], r["side"], r["result"], r.get("version", "")] for r in saved["replayed on"]]
    tell(row="R11.1", changed="nothing", fixed=FIXED, expected="DIFFERENT, exit status 1", control="this test")
    tell(command=made.command, exit_status=made.status, said=[made.first], reached={"replayed on": ran_on}, evidence=EVIDENCE)
    assert (made.status, made.first.split(":")[0]) == (1, DIFFERENT), made.said
    assert [r[2] for r in ran_on] == [AGREES] * 6 and saved["confirmed"] and saved["still open"] == []
    assert all("processor" in r[3] for r in ran_on if r[0] == "native")


def test_r11_1_functions_that_are_equal_show_no_difference(tell, tmp_path):
    """The machine code is not the same: one loads four bytes, and the other eight."""
    case, problem = pair("same-word")
    found, mismatch, _ = judged(case, problem, one("same-word"), ("native", "unicorn"))
    made = ran("verify", HERE / "same-word.toml", "--out", tmp_path / "bundle", "--quiet", "--native")
    tell(row="R11.1", changed="nothing", fixed=FIXED, expected="no difference, and EQUIVALENT with exit status 0", control="this test")
    tell(command=made.command, exit_status=made.status, said=[made.first], evidence=EVIDENCE)
    tell(reached={"replays": told(found), "first difference": mismatch and mismatch.what})
    assert mismatch is None
    assert all(r.result == AGREES and r.record["accesses"] for r in found)
    assert by(found, "native")["left"].record["accesses"] != by(found, "native")["right"].record["accesses"]
    assert (made.status, made.first.split(":")[0]) == (0, EQUIVALENT), made.said


# --------------------------------------------------------------------- R11.2


@pytest.mark.parametrize("engines", ORDERS.values(), ids=ORDERS)
@SIDE
def test_r11_2_another_result_while_it_is_watched_blocks_the_input(tell, after_watching, side, engines):
    case, problem = pair("next-number")
    good, _, before = judged(case, problem, one(), engines)
    changed, untouched = after_watching(problem, side, another_result)
    found, mismatch, doubts = judged(case, problem, one(), engines)
    tell(row="R11.2", changed=changed, fixed=FIXED, expected=f"the {side} side is in conflict, the other agrees, and the input is not confirmed")
    tell(control="test_r11_1_a_real_difference_is_confirmed", evidence=EVIDENCE)
    tell(reached={"engines": engines, "doubt without the fault": before, "side without a fault": untouched, "replays": told(found), "doubt": doubts})
    other = SIDES[side == "left"]
    assert before == "" and mismatch is not None
    # The fault happened once, on that side, in one bit of the result, and the other side ran without it.
    assert [entry["side"] for entry in changed] == [side] and untouched == [other]
    assert int(changed[0]["was"]["registers"]["rax"], 16) ^ int(changed[0]["is"]["registers"]["rax"], 16) == 1
    assert [r.result for r in found if (r.engine, r.side) == ("native", side)] == [DISAGREES]
    rest = [(r.engine, r.side, r.result, r.record) for r in found if (r.engine, r.side) != ("native", side)]
    assert rest == [(r.engine, r.side, r.result, r.record) for r in good if (r.engine, r.side) != ("native", side)]
    assert all(result == AGREES for _, _, result, _ in rest)
    assert f"native contradicts itself about the {side} function" in doubts


@pytest.mark.parametrize("engines", [("lifted", "native"), ("lifted", "unicorn", "native"), ("native", "unicorn", "lifted")], ids="-".join)
@SIDE
def test_r11_2_with_no_other_input_the_verdict_is_unknown(tell, after_watching, side, engines):
    case, problem = pair("next-number")
    before = verified("next-number", engines)
    changed, _ = after_watching(problem, side, another_result)
    outcome = run(case, find_bitwuzla(), jobs=2, engines=engines)
    examples = [outcome.counterexample, *getattr(outcome, "unconfirmed", [])]
    tell(row="R11.2", changed=changed, fixed=FIXED, expected="UNKNOWN", control="the same run without the fault, inside this test", evidence=EVIDENCE)
    tell(reached={"engines": engines, "verdict without the fault": before.verdict, "inputs with the fault": len(changed)})
    tell(said=[f"{outcome.verdict}: {outcome.reason}"])
    assert before.verdict == DIFFERENT and changed and {entry["side"] for entry in changed} == {side}
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "replay"), outcome.reason
    # Every input that it tried met the fault, and none of them is forgotten.
    assert len(examples) == len(changed) and all(example.doubt for example in examples)


@SIDE
def test_r11_2_the_command_ends_with_unknown(tell, tmp_path, side):
    """The fault is inside the new process, which comes to the verdict by itself."""
    log = tmp_path / "log"
    made = ran("verify", HERE / "next-number.toml", "--out", tmp_path / "bundle", "--quiet", "--native", contradict=side, log=log)
    saved = json.loads((tmp_path / "bundle" / "counterexample.json").read_text())
    tell(row="R11.2", changed=made.changed, fixed=FIXED, expected="UNKNOWN, exit status 2", control="test_r11_1_the_command_calls_it_different")
    tell(command=made.command, exit_status=made.status, said=[made.first], evidence=EVIDENCE)
    tell(reached={"process that came to the verdict": made.process, "inputs with the fault": len(made.changed)})
    assert made.changed and {(entry["process"], entry["side"]) for entry in made.changed} == {(made.process, side)}
    assert (made.status, made.first.split(":")[0]) == (2, UNDECIDED), made.said
    assert f"native contradicts itself about the {side} function" in made.first and not saved["confirmed"]


# --------------------------------------------------------------------- R11.3


def conflicting(replays, side):
    """The conflict that the native engine left on record for one side, after a look at everything around it."""
    [wrong], right = [r for r in replays if r.engine == "native" and r.side == side], [r for r in replays if (r.engine, r.side) != ("native", side)]
    assert wrong.result == DISAGREES, (wrong.result, wrong.record.get("no accesses because"))
    assert all(r.result == AGREES and r.record["accesses"] for r in right)
    found = wrong.record["conflict"]
    assert found.keys() == {"between", "difference", "first", "second", "sha256"} and found["first"] != found["second"]
    assert "accesses" not in wrong.record and found["difference"] in wrong.detail
    return found


@pytest.mark.parametrize("place", ["a byte that it stored", "a byte that it left alone"])
@SIDE
def test_r11_3_another_byte_in_memory(tell, after_watching, side, place):
    case, problem = lanes()
    _, _, before = judged(case, problem, control(), ("unicorn", "native"))

    def another_byte(end):
        [stored, *_], alone = sorted(end.changed), 0x601300
        assert alone not in end.changed
        return dataclasses.replace(end, changed={**end.changed, (stored if place == "a byte that it stored" else alone): 0x5A})

    changed, _ = after_watching(problem, side, another_byte)
    found, _, doubts = judged(case, problem, control(), ("unicorn", "native"))
    tell(
        row="R11.3",
        changed=changed,
        fixed=FIXED,
        expected=f"the {side} side is in conflict, with both observations",
        control="the same replay without the fault",
    )
    tell(reached={"doubt without the fault": before, "replays": told(found), "doubt": doubts}, evidence=LANES)
    assert before == "" and len(changed) == 1
    conflict = conflicting(found, side)
    [address] = changed[0]["is"]["memory"]
    assert conflict["between"] == "a run that nobody watched, and a watched one"
    assert f"the byte at {address} was" in conflict["difference"] and "0x5a the second time" in conflict["difference"]
    assert f"{address}: 0x5a" in conflict["second"]["changed bytes"] and f"{address}: 0x5a" not in conflict["first"]["changed bytes"]
    assert f"native contradicts itself about the {side} function" in doubts


@SIDE
def test_r11_3_it_returned_and_then_a_signal_ends_it(tell, monkeypatch, side):
    """The watched process really gets the signal, in the middle of the function."""
    case, problem = pair("next-number")
    _, _, before = judged(case, problem, one(), ("unicorn", "native"))
    ask, step, killed = tracing._ptrace, [], []

    def deadly(request, pid, address=0, data=0):
        if request == tracing._STEP and side_of(problem, starts[-1]) == side:
            step.append(pid)
            if len(step) == 2:
                killed.append({"side": side, "process": pid, "signal": int(signal.SIGSEGV), "before instruction": 2})
                os.kill(pid, signal.SIGSEGV)
        return ask(request, pid, address, data)

    starts, begin = [], tracing._Tracer.__init__
    monkeypatch.setattr(tracing._Tracer, "__init__", lambda self, start, *rest: (starts.append(start), begin(self, start, *rest))[1])
    monkeypatch.setattr(tracing, "_ptrace", deadly)
    found, _, doubts = judged(case, problem, one(), ("unicorn", "native"))
    tell(row="R11.3", changed=killed, fixed=FIXED, expected=f"the {side} side is in conflict, with both endings", control="the same replay without the fault")
    tell(reached={"doubt without the fault": before, "replays": told(found), "doubt": doubts}, evidence=EVIDENCE)
    assert before == "" and len(killed) == 1
    conflict = conflicting(found, side)
    assert conflict["between"] == "a run that nobody watched, and a watched one"
    assert (conflict["first"]["signal"], conflict["second"]["signal"]) == (0, 11)
    # It was stopped before its second instruction, and the engine says where that is.
    where = conflict["second"]["where"]
    assert conflict["difference"] == f"it returned the first time, and it was ended by signal 11 {where} the second time" and where.startswith("at 0x")
    assert f"native contradicts itself about the {side} function" in doubts


#: What the second watched run says differently: how it ended, one of its instructions, or that there was one more.
SECOND_PASS = {
    "another result": lambda seen, steps: (another_result(seen), steps),
    "another access": lambda seen, steps: (seen, [dataclasses.replace(steps[0], accesses=((False, PLACE, 2),)), *steps[1:]]),
    "one more instruction": lambda seen, steps: (seen, [*steps, steps[-1]]),
}


@pytest.mark.parametrize("change", SECOND_PASS.values(), ids=SECOND_PASS)
@SIDE
def test_r11_3_two_watched_runs_do_not_agree(tell, monkeypatch, side, change):
    """Four addresses can be watched at a time, so a load of four bytes takes two runs. Only the second one is changed."""
    case, problem = pair("next-number")
    _, _, before = judged(case, problem, one(), ("unicorn", "native"))
    call, passes, changed = tracing.call, [], []

    def second_differs(*arguments, tracer, **options):
        seen = call(*arguments, tracer=tracer, **options)
        here = side_of(problem, tracer.start)
        passes.append((here, tracer.number, tracer.rounds))
        if (here, tracer.number) != (side, 1):
            return seen
        was = seen, list(tracer.steps)
        seen, tracer.steps[:] = change(seen, list(tracer.steps))
        assert (seen, tracer.steps) != was
        changed.append({"side": here, "watched run": tracer.number + 1})
        return seen

    monkeypatch.setattr(tracing, "call", second_differs)
    found, _, doubts = judged(case, problem, one(), ("unicorn", "native"))
    tell(
        row="R11.3",
        changed=changed,
        fixed=FIXED,
        expected=f"the {side} side is in conflict, with both watched runs",
        control="the same replay without the fault",
    )
    tell(reached={"doubt without the fault": before, "watched runs": passes, "replays": told(found), "doubt": doubts}, evidence=EVIDENCE)
    assert before == "" and [(number, rounds) for here, number, rounds in passes if here == side] == [(0, 2), (1, 2)]
    assert len(changed) == 1
    conflict = conflicting(found, side)
    assert conflict["between"] == "two watched runs"
    assert ("instructions" in conflict["first"]) == ("another result" not in os.environ["PYTEST_CURRENT_TEST"])
    assert f"native contradicts itself about the {side} function" in doubts


#: Which bit of the processor's answer is turned round, in which of the two watched runs, and the question that it answers.
WATCHPOINTS = {
    "a load that it did not see": (0, 0, "touches it", PLACE, True),
    "a load of the byte before": (0, 2, "touches it", PLACE - 1, False),
    "a load of the byte after": (0, 3, "touches it", PLACE + 4, False),
    "a store that nobody makes": (1, 0, "stores to it", PLACE, False),
}


@pytest.mark.parametrize("fault", WATCHPOINTS.values(), ids=WATCHPOINTS)
@SIDE
def test_r11_3_the_processor_contradicts_the_account_of_an_instruction(tell, monkeypatch, side, fault):
    """The account stays as it is. The answer of the debug register is changed where the tracer reads it."""
    number, bit, question, byte, expected = fault
    case, problem = pair("next-number")
    _, _, before = judged(case, problem, one(), ("unicorn", "native"))
    ask, tracers, changed = tracing._ptrace, [], []

    def misled(request, pid, address=0, data=0):
        answer = ask(request, pid, address, data)
        if (request, address) != (tracing._PEEK, tracing._DEBUG + 8 * 6):
            return answer
        tracer = tracers[-1]
        if side_of(problem, tracer.start) != side or tracer.number != number or tracer.steps or changed:
            return answer
        changed.append({"side": side, "watched run": number + 1, "bit": bit, "was": hex(answer), "is": hex(answer ^ 1 << bit)})
        return answer ^ 1 << bit

    begin = tracing._Tracer.__init__
    monkeypatch.setattr(tracing._Tracer, "__init__", lambda self, *rest: (tracers.append(self), begin(self, *rest))[1])
    monkeypatch.setattr(tracing, "_ptrace", misled)
    found, _, doubts = judged(case, problem, one(), ("unicorn", "native"))
    tell(row="R11.3", changed=changed, fixed=f"the account of the instruction, and {FIXED}", control="the same replay without the fault")
    tell(expected=f"the {side} side is in conflict, with the instruction, the address, the question and both answers", evidence=EVIDENCE)
    tell(reached={"doubt without the fault": before, "replays": told(found), "doubt": doubts})
    assert before == "" and len(changed) == 1
    conflict = conflicting(found, side)
    assert conflict["between"] == "what an instruction says that it touches, and what the processor saw"
    start = problem.parties[SIDES.index(side)].function.address
    said = {"instruction": "mov eax, dword ptr [rdi]", "address": hex(start), "byte": hex(byte), "question": question, "expected": expected}
    assert said.items() <= conflict["first"].items()
    assert conflict["second"] == {"seen": not expected, "watchpoint": bit, "status register": changed[0]["is"], "watched run": number + 1}
    assert f"native contradicts itself about the {side} function" in doubts


# --------------------------------------------------------------------- R11.4


def no_debug_registers(monkeypatch):
    def refusing(request, pid, address=0, data=0):
        if request == tracing._POKE and address >= tracing._DEBUG:
            raise OSError(22, "Invalid argument")
        return ask(request, pid, address, data)

    ask = tracing._ptrace
    monkeypatch.setattr(tracing, "_ptrace", refusing)
    return "this machine does not let anybody watch an address"


def no_tracing(monkeypatch):
    ask = native._X86.wait
    monkeypatch.setattr(native._X86, "wait", lambda self: ask(self).replace(b"\x31\xff", b"\xbf\xff\xff\0\0"))  # movl $0xffff, %edi
    return "the kernel lets nobody trace a process here"


@pytest.mark.parametrize("disable", [no_debug_registers, no_tracing], ids=["no debug registers", "no tracing"])
def test_r11_4_without_a_trace_the_evidence_stays_open(tell, monkeypatch, disable):
    case, problem = pair("next-number")
    why = disable(monkeypatch)
    alone, _, doubts = judged(case, problem, one(), ("lifted", "native"))
    helped, _, doubts_then = judged(case, problem, one(), ("lifted", "native", "unicorn"))
    outcome = run(case, find_bitwuzla(), jobs=2, engines=("lifted", "native"))
    left_open, closed = unwatched(alone), unwatched(helped)
    tell(row="R11.4", changed=f"{why}, so there is no watched run at all", fixed=FIXED, control="test_r11_1_a_real_difference_is_confirmed")
    tell(expected="the results count, the missing lists stay open, and another independent engine closes them", evidence=EVIDENCE)
    tell(reached={"replays": told(alone), "doubt": doubts, "still open": left_open, "still open with Unicorn": closed}, said=[outcome.verdict])
    natives = by(alone, "native")
    # The results count, and nobody makes up a contradiction or a list.
    assert all(r.result == AGREES and r.output is not None and "conflict" not in r.record for r in natives.values())
    assert all(r.record["accesses"] is None and r.record["no accesses because"].startswith(why) for r in natives.values())
    assert (doubts, doubts_then, outcome.verdict) == ("", "", DIFFERENT)
    # The lifted code has a list, too, but it is not independent. Unicorn's list closes the gap.
    assert [line.partition(", because ")[0] for line in left_open] == [
        f"no independent engine has recorded what the {side} function loads and stores" for side in SIDES
    ]
    assert closed == [] and all(r.record["accesses"] for r in by(helped, "unicorn").values())


# --------------------------------------------------------------------- R11.5


@pytest.fixture(scope="module")
def accepted(tmp_path_factory):
    """A genuine difference with its evidence, from the command itself."""
    folder = tmp_path_factory.mktemp("accepted") / "bundle"
    return folder, ran("verify", HERE / "next-number.toml", "--out", folder, "--quiet", "--native")


def full(folder, **fault):
    return ran("recheck", folder, "--case", HERE / "next-number.toml", "--regenerate", "--native", **fault)


def replay_of(folder, **fault):
    return ran("replay", folder / "counterexample.json", "--native", **fault)


def both(check, again):
    """The two commands of the review for saved evidence of a difference."""
    replayed = {"command": again.command, "exit status": again.status, "said": again.said.splitlines()}
    return {"command": check.command, "exit_status": check.status, "said": check.said.splitlines(), "replay": replayed}


def made_here(folder):
    """The digests of evidence that a test has made, next to those of the files that it is about."""
    return EVIDENCE | {f"{folder.name}/{path.name}": digest(path) for path in sorted(folder.glob("*.json"))}


def natively(done):
    """The lines of a replay that say what the processor did."""
    return [line.strip() for line in done.said.splitlines() if " on native " in line]


def test_r11_5_the_genuine_evidence_is_confirmed_again(tell, accepted):
    folder, _ = accepted
    check, again = full(folder), replay_of(folder)
    alone = ran("recheck", folder, "--case", HERE / "next-number.toml", clean=True)
    tell(row="R11.5", changed="nothing", fixed=FIXED, expected="exit status 0 from both commands, and 2 where there is no engine", control="this test")
    tell(**both(check, again), evidence=made_here(folder))
    tell(reached={"the clean check, without an engine": {"command": alone.command, "exit status": alone.status, "said": alone.said.splitlines()}})
    assert (check.status, check.first) == (0, f"ACCEPTED: {DIFFERENT}"), check.said
    assert "the difference was run again and confirmed on both sides" in check.said
    assert again.status == 0 and len(natively(again)) == 2 and all(line.endswith("as recorded") for line in natively(again))
    # Without an engine, the file is in order and nobody has confirmed anything.
    assert alone.status == 2 and "UNCONFIRMED" in alone.said


@SIDE
def test_r11_5_a_fresh_contradiction_withdraws_the_confirmation(tell, tmp_path, accepted, side):
    """Status 2: nothing is wrong with the file. But the input does not show a difference any more."""
    folder, _ = accepted
    check = full(folder, contradict=side, log=tmp_path / "check")
    again = replay_of(folder, contradict=side, log=tmp_path / "replay")
    tell(row="R11.5", changed=check.changed, fixed=f"the evidence, and {FIXED}", expected="exit status 2 from both commands, and no confirmation")
    tell(**both(check, again), control="test_r11_5_the_genuine_evidence_is_confirmed_again", evidence=made_here(folder))
    tell(reached={"process of the check": check.process, "process of the replay": again.process, "changed in the replay": again.changed})
    for done in (check, again):
        assert [(entry["process"], entry["side"]) for entry in done.changed] == [(done.process, side)]
        assert done.status == 2 and f"native contradicts itself about the {side} function" in done.said, done.said
    assert "UNCONFIRMED" in check.said and "confirmed on both sides" not in check.said
    assert "not confirmed" in again.said and "reproduced:" not in again.said
    # The other side still agrees, and without the fault everything is as before.
    assert [line.endswith("as recorded") for line in natively(again)] == [side == "right", side == "left"]
    assert (full(folder).status, replay_of(folder).status) == (0, 0)


def contradicted(folder, side):
    """Put a conflict in the record of the native run, as an honest writer would have done, and leave the conclusion as it was."""

    def change(saved):
        [row] = [r for r in saved["replayed on"] if (r["engine"], r["side"]) == ("native", side)]
        value = {"registers": {"rax": hex(WORD)}, "signal": 0}, {"registers": {"rax": hex(WORD ^ 1)}, "signal": 0}
        difference = f"rax was {WORD:#x} the first time and {WORD ^ 1:#x} the second time"
        row |= {"result": DISAGREES, "detail": difference}
        row["conflict"] = {"between": "a run that nobody watched, and a watched one", "difference": difference, "first": value[0], "second": value[1]}

    evidence.edit("counterexample.json", change)(folder)


@SIDE
@pytest.mark.parametrize("says", ["it is confirmed", "it is not confirmed"])
def test_r11_5_a_saved_conflict_does_not_support_the_verdict(tell, tmp_path, accepted, side, says):
    """Status 1: the file calls the functions different, and its own record speaks against it. A new run that goes well does not help."""
    folder = tmp_path / "bundle"
    shutil.copytree(accepted[0], folder)
    contradicted(folder, side)
    if says == "it is not confirmed":
        evidence.edit("counterexample.json", lambda saved: saved.update(confirmed=False))(folder)
    evidence.reseal(folder)
    check, again = full(folder), replay_of(folder)
    tell(row="R11.5", changed=f"the record of the native run of the {side} function has a conflict, {says}, and the manifest fits", fixed=FIXED)
    tell(**both(check, again), expected="exit status 1 from both commands", control="test_r11_5_the_genuine_evidence_is_confirmed_again")
    tell(evidence=made_here(folder))
    for done in (check, again):
        assert done.status == 1 and f"native contradicts itself about the {side} function" in done.said, done.said
    assert "REJECTED" in check.said and "confirmed on both sides" not in check.said and "reproduced:" not in again.said


def test_r11_5_a_conflict_that_the_writer_recorded_stays(tell, tmp_path):
    """The evidence of a run that met the fault. Today everything agrees, and still nobody has explained what happened then."""
    folder = tmp_path / "bundle"
    made = ran("verify", HERE / "next-number.toml", "--out", folder, "--quiet", "--native", contradict="right", log=tmp_path / "log")
    check, again = full(folder), replay_of(folder)
    tell(row="R11.5", changed=made.changed, fixed=f"nothing is changed any more when the evidence is checked. {FIXED}")
    tell(**both(check, again), expected="the record is in order, it claims no difference, and the input stays in doubt")
    tell(control="test_r11_5_the_genuine_evidence_is_confirmed_again", evidence=made_here(folder))
    assert (made.status, check.first) == (2, f"ACCEPTED: {UNDECIDED}"), check.said
    assert "STILL OPEN" in check.said and "native contradicts itself about the right function" in check.said
    assert again.status == 2 and "when this was recorded, native contradicts itself about the right function" in again.said
    assert all(line.endswith("as recorded") for line in natively(again))


# --------------------------------------------------------------------- R11.6


def first_contradicted(folder, side, log):
    """A run whose first input meets the fault, that input, and the one that the verdict rests on."""
    made = ran("verify", HERE / "next-number.toml", "--out", folder, "--native", contradict=f"{side} first", log=log)
    [fault] = made.changed
    decides = json.loads((folder / "counterexample.json").read_text())
    assert (fault["process"], fault["side"]) == (made.process, side)
    return made, fault["input"]["rdi"], decides


@SIDE
def test_r11_6_another_input_decides_and_the_first_one_stays_on_record(tell, tmp_path, side):
    folder = tmp_path / "bundle"
    made, faulty, good = first_contradicted(folder, side, tmp_path / "log")
    listed = json.loads((folder / "result.json").read_text()).get("unconfirmed")
    check, again, failed = full(folder), replay_of(folder), ran("replay", folder / "unconfirmed-1.json", "--native")
    tell(row="R11.6", changed=made.changed, fixed=FIXED, expected="DIFFERENT, on another input, and the one with the conflict stays on record")
    tell(command=made.command, exit_status=made.status, said=made.said.splitlines(), control="test_r11_1_the_command_calls_it_different")
    tell(reached={"input with the fault": faulty, "input that decides": good["inputs"], "listed": listed}, evidence=made_here(folder))
    tell(check={"command": check.command, "exit status": check.status, "said": check.said.splitlines()})
    tell(replays={"of the input that decides": again.status, "of the input in doubt": failed.status})
    # The verdict rests on the input without a conflict.
    assert made.status == 1 and good["inputs"]["P"] != faulty and good["confirmed"]
    assert [r["result"] for r in good["replayed on"]] == [AGREES] * 6
    # The other one is on record, with the reason.
    bad = json.loads((folder / "unconfirmed-1.json").read_text())
    assert (bad["inputs"]["P"], bad["confirmed"]) == (faulty, False)
    assert [(r["engine"], r["side"]) for r in bad["replayed on"] if r["result"] == DISAGREES] == [("native", side)]
    assert made.said.count(f"native contradicts itself about the {side} function") == 1, made.said
    assert [(row["file"], row["conflict"]) for row in listed] == [("unconfirmed-1.json", True)] and "contradicts itself" in listed[0]["because"]
    # Whoever checks the evidence gets the verdict, and learns of the other input as well.
    assert check.status == 0 and "STILL OPEN: the functions differ on the input" in check.said and "unconfirmed-1.json" in check.said, check.said
    assert (again.status, failed.status) == (0, 2) and "when this was recorded, native contradicts itself" in failed.said


@pytest.mark.parametrize("gone", ["the file", "the entry", "both"])
def test_r11_6_the_input_in_doubt_cannot_be_dropped_from_the_evidence(tell, tmp_path, gone):
    """If both are gone and the manifest fits, what is left is good evidence about the other input. Then only a digest from outside can tell."""
    folder = tmp_path / "bundle"
    _, faulty, good = first_contradicted(folder, "left", tmp_path / "log")
    if gone != "the entry":
        (folder / "unconfirmed-1.json").unlink(missing_ok=True)
    if gone != "the file":
        evidence.edit("result.json", lambda result: result.update(unconfirmed=[]))(folder)
    before = full(folder)
    evidence.reseal(folder)
    after = full(folder)
    tell(row="R11.6", changed=f"{gone} of the input in doubt is gone from the evidence", fixed="everything else in the evidence")
    tell(command=after.command, exit_status=after.status, said=after.said.splitlines())
    tell(expected="refused, unless both are gone and the manifest fits", reached={"with the old manifest": [before.status, *before.said.splitlines()]})
    tell(control="test_r11_6_another_input_decides_and_the_first_one_stays_on_record")
    assert good["inputs"]["P"] != faulty
    assert before.status not in (0, 2) and ("result.json was changed" in before.said or "unconfirmed-1.json is missing" in before.said), before.said
    assert (after.status in (0, 2)) == (gone == "both"), after.said
