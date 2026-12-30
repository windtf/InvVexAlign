import zlib

import pytest

from invexalign.solver import SolverMissing, find_bitwuzla

#: Files with many long tests. With ``pytest -n``, each case in them may go to another process.
SPLIT = (
    "test_exceptions", "test_matrix", "test_memory", "test_negatives", "test_parity_paths", "test_parity_traps", "test_proof", "test_r12",
    "test_release", "test_requested_scope", "test_saved_answers", "test_scored_witness",
)  # fmt: skip


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items):
    """With ``pytest -n 4 --dist loadgroup``, tests that share expensive results run in the same process."""
    for item in items:
        item.add_marker(pytest.mark.xdist_group(_group(item)))


def _group(item) -> str:
    file = item.path.stem
    case = item.callspec.id if hasattr(item, "callspec") else item.name
    if file == "test_instructions":  # it takes a while to open the samples of an ISA, so one process gets many
        return f"{case.partition('-')[0]}-{zlib.crc32(case.encode()) % 8}"
    if case == "test_the_report_is_up_to_date":  # to judge every published run takes minutes, and one process does it only once
        return "test_parity_report"
    return f"{file}-{case}" if file in SPLIT else file


@pytest.fixture(scope="session")
def bitwuzla():
    """The pinned solver. Every test that needs it fails loudly without it."""
    try:
        return find_bitwuzla()
    except SolverMissing as problem:
        pytest.fail(str(problem))
