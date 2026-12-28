"""The flaw that the authors fixed in 2020: which versions have it, and that the wrong pair is really wrong."""

import copy
import json

import checker
import erratum
import importer
import listing
import pytest

from invexalign import decoding, image

unicorn = pytest.importorskip("unicorn")
RECORD = json.loads(erratum.RECORD.read_text())
LOGS = checker.unpack(erratum.LOGS.read_bytes())
PAIR = image.load((erratum.FOLDER / "pair").read_bytes())
HISTORICAL = image.load((checker.HERE / "binaries" / "paper_example-gcc-O1").read_bytes())


def test_the_old_version_accepts_a_wrong_program_and_the_pinned_one_does_not():
    assert erratum.problems(RECORD, LOGS) == []
    answers = {(row["build"], row["pair"]): row["answer"] for row in RECORD["runs"]}
    assert answers == {("before", "same"): "yes", ("before", "wrong"): "yes", ("checked", "same"): "yes", ("checked", "wrong"): "no"}


def code(source, name):
    symbol = source.symbol(name)
    return symbol.address, source.code(symbol)


def test_the_logs_are_about_the_code_that_the_next_test_runs():
    for name in ("bitflip_same", "bitflip_wrong"):
        address, found = code(PAIR, name)
        body = list(decoding.decode(found, address))
        assert listing.compare_extracted(name, body, (erratum.FOLDER / f"{name}.s").read_text()).agrees


def flipped(source, name, words):
    """What a function makes of an array, on an engine that has nothing to do with either checker."""
    engine = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_64)
    address, found = code(source, name)
    base, array, stack, back = 0x10000, 0x200000, 0x800000, 0x900000
    for place, size in ((base, 0x1000), (array, 0x10000), (stack, 0x1000), (back, 0x1000)):
        engine.mem_map(place, size)
    engine.mem_write(base + address % 0x1000, found)
    before = bytes((7 * n + 1) % 256 for n in range(4 * words))
    engine.mem_write(array, before)
    engine.mem_write(stack + 0x800, back.to_bytes(8, "little"))
    x86 = unicorn.x86_const
    for register, value in ((x86.UC_X86_REG_RSP, stack + 0x800), (x86.UC_X86_REG_RDI, array), (x86.UC_X86_REG_RSI, words)):
        engine.reg_write(register, value)
    engine.emu_start(base + address % 0x1000, back)
    return before, bytes(engine.mem_read(array, 4 * words))


@pytest.mark.parametrize("words", [0, 1, 2, 17, 1023, 1024, 1025, 4000])
def test_the_wrong_program_is_wrong_from_1024_words_on(words):
    before, right = flipped(HISTORICAL, "bitflip", words)
    assert right == bytes(255 - byte for byte in before)
    assert flipped(PAIR, "bitflip_same", words)[1] == right
    assert (flipped(PAIR, "bitflip_wrong", words)[1] == right) == (words < 1024)


def test_no_test_of_the_authors_is_long_enough_to_notice():
    assert max(int(test["rsi"], 16) for test in importer.load_tests("paper_example")) < 1024


def test_which_runs_the_flaw_may_touch():
    assert erratum.standing(importer.REVISION) == erratum.standing(f"{importer.REVISION}-dirty") == "patched"
    assert erratum.standing(erratum.BEFORE) == "original"
    archived = json.loads(importer.INDEX.read_text())["runs"]
    assert {erratum.standing(run["checker revision"]) for run in archived.values()} == {"uncertain"}


@pytest.mark.parametrize(
    "change, reason",
    [
        (lambda record, logs: record["runs"].pop(), "does not have exactly the four runs"),
        (lambda record, logs: logs.pop("before-wrong.log"), "is not the log that was recorded"),
        (lambda record, logs: record["runs"][1].update(answer="no"), "has another ending than the record"),
        (lambda record, logs: record["runs"][1].update(revision=erratum.PINNED), "is from another version"),
        (lambda record, logs: logs.update({"before-wrong.log": logs["before-same.log"]}), "is about other programs"),
    ],
)
def test_logs_that_show_something_else_are_noticed(change, reason):
    record, logs = copy.deepcopy(RECORD), dict(LOGS)
    change(record, logs)
    assert any(reason in line for line in erratum.problems(record, logs)), erratum.problems(record, logs)
