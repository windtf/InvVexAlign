import pytest

from invexalign.solver import SolverMissing, find_bitwuzla


@pytest.fixture(scope="session")
def bitwuzla():
    """The pinned solver. Every test that needs it fails loudly without it."""
    try:
        return find_bitwuzla()
    except SolverMissing as problem:
        pytest.fail(str(problem))
