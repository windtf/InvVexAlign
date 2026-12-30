"""Each theorem is written down once, and both checkers are asked for exactly that."""

import dataclasses
import shutil

import contracts
import pytest

ALL = contracts.names()
#: One of each kind: with and without read-only data, a result, other tests, other options.
SAMPLE = ("paper_example", "strlen", "aplas17", "s000-gcc", "s112-llvm", "s176-gcc", "sum1d-gcc", "vpvts-llvm")
needs_ruby = pytest.mark.skipif(not (shutil.which("ruby") and shutil.which("bash")), reason="the authors' script for TSVC is written in Ruby")


def test_there_is_one_theorem_for_each_comparison():
    assert len(ALL) == len(set(ALL)) == 59
    assert len({contracts.contract(name).digest for name in ALL}) == 59
    assert {contracts.contract(name).profile for name in ALL} == {"historical"}


@needs_ruby
@pytest.mark.parametrize("name", SAMPLE)
def test_our_command_asks_for_what_the_authors_script_asks_for(name):
    assert contracts.disagreements(name) == []


@needs_ruby
@pytest.mark.parametrize(
    "part, change, setting",
    [
        ("contract", {"assume": "(t_%rdi<=16)"}, "--assume"),
        ("contract", {"exit": ("rax", "rbx", "rsp", "rbp", "r12", "r13", "r14", "r15")}, "--live_out"),
        ("contract", {"entry": ("rdi",)}, "--def_in"),
        ("contract", {"heap_out": False}, "--heap_out"),
        ("contract", {"stack_out": True}, "--stack_out"),
        ("contract", {"rodata": None}, "--rodata"),
        ("search", {"target_bound": 5}, "--target_bound"),
        ("search", {"rewrite_bound": None}, "--rewrite_bound"),
        ("search", {"tests": "TSVC/testcases/128"}, "--testcases"),
        ("search", {"options": ("--solver", "cvc4")}, "--solver"),
    ],
)
def test_an_adapter_that_changes_a_setting_is_caught(monkeypatch, part, change, setting):
    genuine = getattr(contracts, part)
    monkeypatch.setattr(contracts, part, lambda name: dataclasses.replace(genuine(name), **change))
    found = contracts.disagreements("s000-gcc")
    assert any(f": {setting} is " in line for line in found), found


@needs_ruby
def test_an_adapter_that_swaps_the_programs_is_caught(monkeypatch):
    files = contracts.reference_files("s000-gcc")
    monkeypatch.setattr(contracts, "reference_files", lambda name: {**files, "target": files["rewrite"], "rewrite": files["target"]})
    assert len(contracts.disagreements("s000-gcc")) == 2


def test_the_order_of_options_and_registers_does_not_matter():
    first = contracts.settings(["x", "--live_out", "{ %rax %rbx }", "--heap_out", "--assume", "a"])
    assert first == contracts.settings(["x", "--assume", "a", "--heap_out", "--live_out", "{ %rbx %rax }"])
    assert first != contracts.settings(["x", "--assume", "a", "--live_out", "{ %rbx %rax }"])
    with pytest.raises(contracts.ContractError, match="given twice"):
        contracts.settings(["x", "--heap_out", "--heap_out"])


def test_a_fact_about_the_theorem_changes_its_identity():
    case = contracts.contract("vdotr-gcc")
    same = [dataclasses.replace(case)]
    other = [
        dataclasses.replace(case, exit=("rax", *case.exit)),
        dataclasses.replace(case, assume_smt={}),
        dataclasses.replace(case, rodata="TSVC/rodata"),
        dataclasses.replace(case, arrays=case.arrays[1:]),
        dataclasses.replace(case, semantics={**case.semantics, "faults": "none"}),
    ]
    assert {found.digest for found in same} == {case.digest}
    assert len({case.digest, *(found.digest for found in other)}) == 6


#: What the records of the authors' runs name, for the version that they were made under.
FIRST = {
    "paper_example": "6838fcf6d5403f6553f3492a77e92230b3a899a2c6b23ba49551c429d40cb442",
    "strlen": "818f8a5e43694f8d0cc9ff8c8024c290174f98781f23b3bea93d7df254157348",
    "s000-gcc": "850a7db796e7de06b444746b1a70ccdb402f624434874b50237e10b27d584afe",
}


@pytest.mark.parametrize("name", FIRST)
def test_an_earlier_version_still_has_its_identity(name):
    assert contracts.contract(name).version == 2
    assert contracts.earlier(name)[1].digest == FIRST[name]
    assert contracts.recorded(name, {"version": 1, "sha256": FIRST[name]}) == contracts.earlier(name)[1]
    today = contracts.contract(name)
    assert contracts.recorded(name, {"version": 2, "sha256": today.digest}) == today
    # A version and a digest that do not belong together name nothing.
    assert contracts.recorded(name, {"version": 2, "sha256": FIRST[name]}) is None
    assert contracts.recorded(name, {"version": 1, "sha256": today.digest}) is None
    assert contracts.recorded(name, {"version": 3, "sha256": today.digest}) is None


@pytest.mark.parametrize("name", ALL)
def test_versions_differ_in_words_only(name):
    then, now = contracts.earlier(name)[1], contracts.contract(name)
    assert contracts.reworded(then, now) == ["addresses"]
    assert contracts.reworded(now, now) == []


@pytest.mark.parametrize("change", [{"exit": ("rax",)}, {"assume": ""}, {"rodata": None, "arrays": ()}, {"heap_out": False}, {"entry": ()}], ids=str)
def test_another_theorem_is_not_another_version(change):
    now = contracts.contract("s000-gcc")
    with pytest.raises(contracts.ContractError, match="two theorems"):
        contracts.reworded(dataclasses.replace(contracts.earlier("s000-gcc")[1], **change), now)


def test_what_a_command_leaves_out_has_a_value_too():
    assert contracts.search("paper_example").effective()["rewrite_bound"] == 2
    assert contracts.search("strlen").effective()["rewrite_bound"] == 2
    assert contracts.search("s000-gcc").effective()["rewrite_bound"] == 30


def test_a_result_that_is_not_compared_is_named():
    kinds = {name for name in ALL if contracts.contract(name).returns and not {"rax", "eax"} & set(contracts.contract(name).exit)}
    assert {"vdotr-gcc", "vdotr-llvm"} <= kinds
    named = {name for name in ALL if contracts.contract(name).unobserved_result}
    assert named == {"vdotr-gcc", "vdotr-llvm"}
