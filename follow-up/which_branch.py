"""Shows which branch of the first test of the review ran. For that it notes each line of the test that is executed, and changes nothing."""

import inspect
import sys

import pytest

NAME = "test_collect_preserves_published_archive_on_case_collision"
shown = []


@pytest.hookimpl(wrapper=True)
def pytest_pyfunc_call(pyfuncitem):
    if pyfuncitem.name != NAME:
        return (yield)
    code, ran = pyfuncitem.function.__code__, set()

    def follow(frame, event, argument):
        if frame.f_code is code:
            ran.add(frame.f_lineno)
            return follow

    before = sys.gettrace()
    sys.settrace(follow)
    try:
        return (yield)
    finally:
        sys.settrace(before)
        lines, first = inspect.getsourcelines(pyfuncitem.function)
        start = next(number for number, line in enumerate(lines) if "if other.exists():" in line)
        shown.extend(f"{'ran' if number in ran else '   '} {number:5} {line.rstrip()}" for number, line in enumerate(lines[start:], first + start))


def pytest_terminal_summary(terminalreporter):
    terminalreporter.section("the end of the first test of the review: which lines ran")
    for line in shown:
        terminalreporter.write_line(line)
