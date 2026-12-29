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


def test_what_a_command_leaves_out_has_a_value_too():
    assert contracts.search("paper_example").effective()["rewrite_bound"] == 2
    assert contracts.search("strlen").effective()["rewrite_bound"] == 2
    assert contracts.search("s000-gcc").effective()["rewrite_bound"] == 30


def test_a_result_that_is_not_compared_is_named():
    kinds = {name for name in ALL if contracts.contract(name).returns and not {"rax", "eax"} & set(contracts.contract(name).exit)}
    assert {"vdotr-gcc", "vdotr-llvm"} <= kinds
    named = {name for name in ALL if contracts.contract(name).unobserved_result}
    assert named == {"vdotr-gcc", "vdotr-llvm"}
