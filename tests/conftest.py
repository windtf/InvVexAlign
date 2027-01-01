import zlib

import pytest

from invexalign.solver import SolverMissing, find_bitwuzla

#: Files with many long tests. With ``pytest -n``, each case in them may go to another process.
SPLIT = (
    "test_exceptions", "test_matrix", "test_memory", "test_negatives", "test_parity_paths", "test_parity_traps", "test_proof", "test_r12",
    "test_release", "test_requested_scope", "test_saved_answers", "test_saved_claim", "test_saved_witness", "test_saved_witness_avx_and_signals",
    "test_scored_witness",
)  # fmt: skip

FORENSIC_MODULES = frozenset({
    "test_parity_further", "test_r10", "test_r11", "test_r11_avx_and_signals", "test_r12", "test_r12_elsewhere", "test_r12_places",
    "test_requested_scope", "test_saved_answers", "test_saved_answers_elsewhere", "test_saved_claim", "test_saved_witness",
    "test_saved_witness_avx_and_signals", "test_scored_witness", "test_sibling_replay", "test_sibling_replay_avx_and_signals",
})  # fmt: skip
INSTRUCTIONS_MODULES = frozenset({"test_instructions"})
SLOW_MODULES = frozenset({
    "test_branches", "test_exceptions", "test_large", "test_matrix", "test_memory", "test_mutants", "test_negatives", "test_parity_blind",
    "test_parity_candidate", "test_parity_paths", "test_parity_report", "test_parity_search", "test_parity_wider", "test_promises", "test_proof",
    "test_release", "test_tracing",
})  # fmt: skip
REPORT_TESTS = frozenset({"test_the_report_is_up_to_date"})
SLOW_TESTS = frozenset({
    "test_the_comparisons_of_the_paper_leave_their_code_alone", "test_the_proofs_for_the_record_rest_on_these_kinds_of_facts",
})  # fmt: skip

TIERS_BY_MODULE = {"forensic": FORENSIC_MODULES, "instructions": INSTRUCTIONS_MODULES, "slow": SLOW_MODULES}
TIERS_BY_TEST = {"report": REPORT_TESTS, "slow": SLOW_TESTS}


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items):
    """With ``pytest -n 4 --dist loadgroup``, tests that share expensive results run in the same process.

    The other markers say which tests ``make test-fast`` leaves out. ``make test`` runs all of them.
    """
    for item in items:
        item.add_marker(pytest.mark.xdist_group(_group(item)))
        for tier in _tiers(item):
            item.add_marker(tier)


def _tiers(item) -> list[str]:
    by_module = {tier for tier, modules in TIERS_BY_MODULE.items() if item.path.stem in modules}
    by_test = {tier for tier, tests in TIERS_BY_TEST.items() if _function(item) in tests}
    return sorted(by_module | by_test)


def _function(item) -> str:
    return getattr(item, "originalname", None) or item.name.partition("[")[0]


def _group(item) -> str:
    file = item.path.stem
    case = item.callspec.id if hasattr(item, "callspec") else item.name
    if file == "test_instructions":  # it takes a while to open the samples of an ISA, so one process gets many
        return f"{case.partition('-')[0]}-{zlib.crc32(case.encode()) % 8}"
    return f"{file}-{case}" if file in SPLIT else file


@pytest.fixture(scope="session")
def bitwuzla():
    """The pinned solver. Every test that needs it fails loudly without it."""
    try:
        return find_bitwuzla()
    except SolverMissing as problem:
        pytest.fail(str(problem))
