"""A fixture for the tests of the second review: ``tell`` keeps what a test saw.

It ends up in pytest's JUnit report. ``tools/review.py`` reads it there, for the code that had the fault and for
today's, and puts the two side by side. A test says ``pytest_plugins = ["telling"]`` to get it.
"""

import json

import pytest


@pytest.fixture
def tell(record_property):
    """Keep some facts about the test that is running. Tell them before the test decides, so that a failure leaves them too."""

    def keep(**facts):
        for name, value in facts.items():
            record_property(name.replace("_", " "), json.dumps(value, ensure_ascii=False))

    return keep
