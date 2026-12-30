# PR 2 at `15078a08`: the logs

Everything here is about [PR 2](https://github.com/windtf/invexalign/pull/2):

| | |
| --- | --- |
| Commit | `15078a081df42a4841ec1b334b2ec5ac5a62b245f91c2490aa5c47d0dbb4cf42` |
| Base | `d3211a49a25304331592a128f3675e40243de129216d1ee4830948813c92b4aa`, the head of PR 1 |
| The commit that was reviewed | `b49470e3f1b737ee591e775efa38e1f14859d17f68ffab46ed2e0ff50e49dd5f` |
| Repair of R10 | `c2f69e027893e508876946d5b5cc959a2b67ea36eb035c6b2a3616d26f1858f0` |
| Repair of R11 | `b5beefb952670c04743d1aca87451d8461bb802181e65feb6e88195bf51386ad` |
| Checkout | a new clone from GitHub for each job, with no changed or extra file before the first step. After the last step the only one is `docs/benchmark.md` in the job `original-40`, where `make report` wrote down the times of its own run |

**The whole workflow passes on this commit. R10 and R11 are closed here: every row of the review has its tests, and each one ran with its trigger, its control and its evidence.** What this evidence supports is the foundations. It shows no proof of any of the 59 comparisons, because none counts in this PR.

| What the review asks for | What came out | Log |
| --- | --- | --- |
| Setup, Appendix A, fixtures, lint | all end with status 0 | [final](#final) |
| All tests | 3,237 ran, 3,237 passed, none was skipped. 1,379 seconds | [log](final/logs/verify/06-test.log), [each test with its time](final/tests.json), [JUnit](final/tests.xml), [the names that pytest collects](final/logs/verify/10-the-names-of-all-tests.log) |
| Each extra package in an environment of its own | status 0 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| The demonstration | status 0 | [log](final/logs/verify/08-run-the-demonstration.log) |
| The new and the committed bit-flip proofs, checked on a second system that has only Python and the solver | all four are accepted: 113, 89, 101 and 77 obligations hold | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| R10 | on the reviewed commit 31 of 65 tests fail, and here all 65 pass | [every test](final/review/R10.md), [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log) |
| R11 | on the reviewed commit 50 of 56 tests fail, and here all 56 pass | [every test](final/review/R11.md), [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log) |
| The findings of the first review that belong here | tests that fail on the old code, while all pass here: R1 80 of 98, R2 35 of 118, R3 19 of 22, R5 17 of 57, R6 23 of 86, R8 10 of 16, MOVSS 3 of 6 | [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log) |
| The project's own 40 cases | compared name by name, 40 of 40 give the outcome that they gave before this work | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log), [the runs](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| The import made again, P01 to P06, and the 59 comparisons with the tool as it was before | no difference | [import](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log), [P01 to P06](final/logs/import/04-p01-to-p06-test-by-test.log), [the 59](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |

R12 is not in this commit, because the ledger of the candidate came with PR 3.

## R10 and R11, test by test

| Finding | One line for each test and parameter | The full record |
| --- | --- | --- |
| R10 | [R10.md](final/review/R10.md) | [R10.json](final/review/R10.json) |
| R11 | [R11.md](final/review/R11.md) | [R11.json](final/review/R11.json) |

The full record of a test says which row of the review it belongs to, the command and its exit status, what was changed and what stayed as it was, which state the test reached, what was expected, which control goes with it, what the old and the new code did, and the digests of the files that it is about. On the old code the tests are today's, put into the unpacked source of `b49470e3`. That commit needs a function of Python 3.13, so one file with this function is added to it. The record names the file with its digest.

To repeat them in a checkout: `make review FINDING="R10 R11"`. The review's own two commands and its script need nothing but Python and the solver:

    export INVEXALIGN_BITWUZLA=$PWD/.tools/bitwuzla/bin/bitwuzla
    PYTHONPATH=src python3 -S tests/unaligned/check_empty_alignment.py
    PYTHONPATH=src python3 -S -m invexalign.cli recheck tests/unaligned/second-one-bit-no-graph --case cases/mix-one-bit.toml
    .venv/bin/python -m invexalign.cli recheck tests/unaligned/second-one-bit-no-graph --case cases/mix-one-bit.toml --regenerate

## The commit that was reviewed did not work with Python 3.12

The project promises Python 3.12. But `b49470e3` calls `itertools.batched` with an argument that only Python 3.13 knows, in one line of the search. The machine on which it was written has 3.13. So nobody saw it until the first run here, in Ubuntu 24.04 with its Python 3.12.3: 346 of 3,236 tests did not pass, 150 of them failed and 196 ended with an error, and the demonstration and the extra packages failed as well ([that run](#first)). Commit `3a70b3435b24d0d7a83e109fe00cee460b5606f9769327f13cec9abc2ec76afe` repairs the line, and with it the whole workflow passes ([second](#second)). The last commit only lets `make review` show the old faults with Python 3.12.


## Where it ran

Ubuntu 24.04.5 LTS in new containers, on Linux 6.18.44 with an Intel Xeon at 2.10 GHz, three of its four cores, and 16 GB of memory. Python 3.12.3, clang, lld and llvm 18.1.3, GCC 13.3.0, qemu-user 8.2.2, Unicorn 2.1.4, Bitwuzla 0.11.1. Processes can be watched (`ptrace`), and the debug registers work. [The log](final/logs/verify/09-what-this-job-ran-on.log) has all packages with their versions, the processor's features and what the kernel allows.

| | SHA-256 |
| --- | --- |
| `requirements.lock` | `17a5221b2fed21b9fe51f08b3d2ee7c31d86a5f6fc4bf0c5de025f84fa08d814` |
| The program Bitwuzla 0.11.1 | `050b8eaa325a867150b0f0a357aa8c18f38e6dc379862bcc9c05e1aa53cc7e33` |

## How it differs from GitHub's own run

GitHub has not run any step of PR 2, because it refuses to start jobs until the account's billing is settled. So [clean_run.py](../runner/clean_run.py) reads the workflow of the commit and runs every step of it as it stands. The differences are the ones that [PR 1's page](../pr1/README.md#how-it-differs-from-githubs-own-run) lists. The workflow itself has one step more than the one that was reviewed for PR 1: it tries each extra package alone.

## All runs, with their failures

| Run | Commit | What it was | How it ended |
| --- | --- | --- | --- |
| [first](#first) | `601b6d50` | the workflow, the import and the 40 cases | **346 of 3,236 tests did not pass**, and so did the extra packages, the demonstration and 26 of the 40 cases, all because of Python 3.12. The second job had no proofs to check |
| [second](#second) | `3a70b343` | the same after the repair | all pass, 3,236 of 3,236 tests |
| [interrupted](#interrupted) | `15078a08` | the same on the last commit | the computer restarted after 22 minutes. The import had passed, and 77 percent of the tests had run without a failure |
| [no-network](#no-network) | `15078a08` | started again right after the restart, twice | the containers still looked for the network where it had been before the restart, so the compiler could not be installed. Stopped by hand |
| [one-failed](#one-failed) | `15078a08` | the same once more, from new clones, while other jobs of mine used the same computer | **1 of 3,237 tests failed**, `tests/test_mutants.py::test_the_judge_finds_no_fault_with_the_fixture[aarch64]`. It runs a small function in an emulator, and an emulated run did not end within its five seconds. All other steps and jobs passed |
| [failed-test](#failed-test) | `15078a08` | only that test, five times, in a new container | it passes each time, in about half a second |
| [final](#final) | `15078a08` | the whole workflow once more, from new clones, with nothing else on the computer | **all pass, 3,237 of 3,237 tests, and both jobs of the workflow are green** |

The limit of five seconds is as it was. Only the load of the computer changed between the last two complete runs. The jobs beside the workflow (the review, the import and the 40 cases) ran after it in the final run, and not at the same time.

The computer restarted three times during the final run, each time after both jobs of the workflow had ended. The first restart cut off the job with the review's tests, and the other two cut off the 40 cases. So these two jobs ran separately from the rest: each of them began again in a new container, with a new clone. The logs of the tries that were cut off are here as well ([review](final/interrupted/review-1), [40 cases, first try](final/interrupted/original-40-1), [40 cases, second try](final/interrupted/original-40-2)). Nothing that had ended was run again. While the last two jobs, the import and the 40 cases, ran on three of the four cores, single tests for the later pull requests ran on the fourth.


## Do it again

    runner/quiet.sh 15078a081df42a4841ec1b334b2ec5ac5a62b245f91c2490aa5c47d0dbb4cf42 \
        d3211a49a25304331592a128f3675e40243de129216d1ee4830948813c92b4aa \
        FOLDER runner/pr2.json verify,recheck review import original-40

It needs Docker and the two images from the files in [runner](../runner). [quiet.sh](../runner/quiet.sh) starts [clean_run.py](../runner/clean_run.py) for one group of jobs after another. [pr2.json](../runner/pr2.json) has the jobs beside the workflow. `runner/third_version.py` made the runs `first` and `second`, and `runner/clean_run.py` the later ones. Each `summary.json` names the digest of the program that made it. The two runs that were cut off have no summary.

