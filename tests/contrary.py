"""SYNTHETIC: runs parity/candidate.py in a throwaway clone, with the judge's answer about some attempts replaced.

    python tests/contrary.py '{"20270101T000000Z-s000-gcc-control": "DIFFERENT"}' first show s000-gcc

A sound tool never gives two contrary answers about one comparison, so no genuine pair of attempts can show what comes
of it. The attempts, their files and all other rules are the real ones. "last" lets every folder list its files in the
opposite order. No answer from here goes into any score.
"""

import json
import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1] / "parity")]

import candidate  # noqa: E402
import judge  # noqa: E402


def main(answers, order, *arguments):
    genuine, listed = judge.judge, pathlib.Path.iterdir

    def judged(folder, *rest, **options):
        answer = genuine(folder, *rest, **options)
        return {**answer, "verdict": answers[folder.name], "reason": "SYNTHETIC"} if folder.name in answers else answer

    judge.judge = judged
    if order == "last":
        pathlib.Path.iterdir = lambda folder: iter(sorted(listed(folder), reverse=True))
    sys.argv = ["parity/candidate.py", *arguments]
    return candidate.main()


if __name__ == "__main__":
    sys.exit(main(json.loads(sys.argv[1]), *sys.argv[2:]))
