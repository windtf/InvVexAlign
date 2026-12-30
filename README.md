# The second review of PRs 1 to 4: where things stand

This page is for the reviewer. It answers *InvVexAlign-PR-Review-2-R10-R12.md*. A program made it from the logs and records on this branch and in the pull requests ([how](runner/handoff.py)). [handoff.json](handoff.json) has the same for another program: every test with its parameter, every run, and every number below.

This branch holds logs and nothing else, and shares no history with the code.

## Decisions

| Finding | Decision | What the tests show |
| --- | --- | --- |
| **R10**, a proof without an alignment is accepted | **OPEN**. Repaired in PRs 2 and 3. PR 4 has to show it, too | PR 2: 31 of 65 tests fail on `b49470e3`, and all 65 pass now. PR 3: 31 of 65 tests fail on `b49470e3`, 31 of 65 tests fail on `61b8c05b`, and all 65 pass now |
| **R11**, two runs on the processor that contradict each other confirm a difference | **OPEN**. Repaired in PRs 2 and 3. PR 4 has to show it, too | PR 2: 50 of 56 tests fail on `b49470e3`, and all 56 pass now. PR 3: 50 of 56 tests fail on `b49470e3`, 50 of 56 tests fail on `61b8c05b`, and all 56 pass now |
| **R12**, collecting can lose runs, and a check of nothing passes | **OPEN**. Repaired in PR 3. PR 4 has to show it, too | PR 3: 31 of 49 tests fail on `61b8c05b` (2 of them for another reason than the fault), and all 49 pass now |

| Pull request | Commit that was reviewed | Commit now | Base now | Decision |
| --- | --- | --- | --- | --- |
| [PR 1](https://github.com/windtf/invexalign/pull/1), the import | the same | `d3211a49a25304331592a128f3675e40243de129216d1ee4830948813c92b4aa` | `3c0375c1`, `main` | **READY**. [All logs](pr1/README.md) |
| [PR 2](https://github.com/windtf/invexalign/pull/2), the foundations | `b49470e3f1b737ee591e775efa38e1f14859d17f68ffab46ed2e0ff50e49dd5f` | `15078a081df42a4841ec1b334b2ec5ac5a62b245f91c2490aa5c47d0dbb4cf42` | `d3211a49`, the head of PR 1 | **READY**. [All logs](pr2/README.md) |
| [PR 3](https://github.com/windtf/invexalign/pull/3), the verifier | `61b8c05b7389708ff181c810e3cf0fa1b4a3ae16c1f586068714f11055ddfb56` | `b56f3b99bc4f0a81fb7b9b7f3a41976812b4a25efbd2852aac7a6899ccc97da5` | `15078a08`, the head of PR 2 | **READY**. [All logs](pr3/README.md) |
| [PR 4](https://github.com/windtf/invexalign/pull/4), the coverage | the same | `68883db19e65218577cbbeac79a3f44f4a478938fa10809b9dfcca751291bd65` | `61b8c05b`, the reviewed head of PR 3 | **OPEN**. The three repairs are not here yet |

| Gate | Decision | First thing in the way | Conditions with a test | Comparisons proved |
| --- | --- | --- | --- | --- |
| A, existing behaviour | OPEN | The program that decides the gates for a release is not written yet | 18 of 18 |  |
| B, the 20 public comparisons | OPEN | The repaired version has not run them yet | 4 of 4 | 20 of 20 |
| C, the 59 comparisons of the paper | OPEN | The repaired version has not run them yet | 6 of 6 | 59 of 59 |
| D, everything that the original supports | OPEN | The list of what the original supports is not in any of these pull requests | 0 of 5 |  |
| E, wider coverage | OPEN | The wider cases E01 to E04 are not in any of these pull requests | 0 of 4 |  |
| R, reliability and maintenance | OPEN | Some conditions have no test yet, the first being that learning may use the validation runs | 116 of 134 |  |

The last two columns come from `parity/report.json` in PR 4, and count what is in that commit.

## Every test and every attempt

| | R10 | R11 | R12 |
| --- | --- | --- | --- |
| PR 2 | [R10](pr2/final/review/R10.md) | [R11](pr2/final/review/R11.md) |  |
| PR 3 | [R10](pr3/final/review/R10.md) | [R11](pr3/final/review/R11.md) | [R12](pr3/final/review/R12.md) |

Each line on those pages is one test with one parameter: what was changed, what stayed as it was, what the old and the new code did, and the control that goes with it. The `.json` file next to a page has the full record, with the command, its exit status, and the digests of the files.

**The runs.** *Expected* is every run that was ever published under a name, whatever came out. *Newly run* are those that the repaired version made itself. Only these can count for it. [attempts.md](attempts.md) has a line for each of them.

| Series | Run by | Expected | Recovered | Checked | Rejected | Unavailable | Newly run | Proofs that hold | Differences that hold |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [`m3`](attempts.md#m3) | `d9bf3bb2` | 2 | 2 | 2 | 0 | 0 | 0 | 1 | 1 |
| [`m3b`](attempts.md#m3b) | `e786493f` | 2 | 2 | 2 | 0 | 0 | 0 | 1 | 1 |
| [`m3c`](attempts.md#m3c) | `f67422f6` | 2 | 2 | 2 | 0 | 0 | 2 | 1 | 1 |

**From m3b to m3c.** Answers that are new: none. Answers that are lost: none.

## How to repeat it

From a clean checkout of the commit in the table above, on Ubuntu 24.04 with `clang-18`, `lld-18`, `llvm-18` and `qemu-user`:

| Command | What it does |
| --- | --- |
| `make setup` | installs the pinned packages and Bitwuzla into the checkout |
| `make review FINDING=R10` | the tests for R10, on the reviewed code and on this one. The same for `R11`, and from PR 3 on for `R12` |
| `make test` | all tests |

The runs of the comparisons, from the commit of PR 3 on:

| Command | What it does |
| --- | --- |
| `make parity-recheck SERIES=m3b` | the two runs that the review names, unpacked and judged afresh. It prints the digests of the records first |
| `make parity-recheck` | the same for every series, also those of earlier versions |
| `.venv/bin/python parity/candidate.py check --series m3b --record --keep FOLDER` | the same for one series. It writes the record that names both versions, and keeps the reports and logs of all checks in a folder |
| `make parity-case CASE=s000-gcc` and `make parity-case CASE=s000-gcc VARIANT=wrong-lane` | the new runs for M3: the proof by induction, and the wrong lane that a second engine confirms |
| `make parity-report` | writes the report of the present version from the records |
| `.venv/bin/python parity/report.py --check` | the same, compared with the committed report. It changes nothing and fails if one number differs |

[runner/clean_run.py](runner/clean_run.py) makes a run like the ones here: a new container for each job, a fresh clone from GitHub, and then the steps of the workflow file of that commit.

