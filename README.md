# The second review of PRs 1 to 4: where things stand

This page is for the reviewer. It answers *InvVexAlign-PR-Review-2-R10-R12.md*. A program made it from the logs and records on this branch and in the pull requests ([how](runner/handoff.py)). [handoff.json](handoff.json) has the same for another program: every test with its parameter, every run, and every number below.

PRs 2 and 3 stand here at the commits that answered this review. The third review and its follow-up came after that, so both have newer commits, and [the page about those reviews](https://github.com/windtf/invexalign/blob/3b7094cf985a026558ea5f5943a707fc1e42eec58f3837af9b8bfbdfd9cef369/README.md) has their logs. PR 4 is the newest one, and has all of these repairs.

This branch holds logs and nothing else, and shares no history with the code.

## Decisions

| Finding | Decision | What the tests show |
| --- | --- | --- |
| **R10**, a proof without an alignment is accepted | **CLOSED** | PR 2: 31 of 65 tests fail on `b49470e3`, and all 65 pass now. PR 3: 31 of 65 tests fail on `b49470e3`, 31 of 65 tests fail on `61b8c05b`, and all 65 pass now. PR 4: 72 of 132 tests fail on `68883db1`, and all 132 pass now |
| **R11**, two runs on the processor that contradict each other confirm a difference | **CLOSED** | PR 2: 50 of 56 tests fail on `b49470e3`, and all 56 pass now. PR 3: 50 of 56 tests fail on `b49470e3`, 50 of 56 tests fail on `61b8c05b`, and all 56 pass now. PR 4: 70 of 79 tests fail on `68883db1`, and all 79 pass now |
| **R12**, collecting can lose runs, and a check of nothing passes | **CLOSED** | PR 3: 31 of 49 tests fail on `61b8c05b` (2 of them for another reason than the fault), and all 49 pass now. PR 4: 41 of 58 tests fail on `68883db1` (10 of them for another reason than the fault), and all 58 pass now |

| Pull request | Commit that was reviewed | Commit now | Base now | Decision |
| --- | --- | --- | --- | --- |
| [PR 1](https://github.com/windtf/invexalign/pull/1), the import | the same | `d3211a49a25304331592a128f3675e40243de129216d1ee4830948813c92b4aa` | `3c0375c1`, `main` as it was before | **MERGED** as [`815e4b4c`](https://github.com/windtf/invexalign/commit/815e4b4c47e70568e1c6949d9fc1fd23f56e01d12900d63223fd19750ce7ce0d), with the same files. [All logs](pr1/README.md) |
| [PR 2](https://github.com/windtf/invexalign/pull/2), the foundations | `b49470e3f1b737ee591e775efa38e1f14859d17f68ffab46ed2e0ff50e49dd5f` | `15078a081df42a4841ec1b334b2ec5ac5a62b245f91c2490aa5c47d0dbb4cf42` | `d3211a49`, the head of PR 1. The merge in `main` has the same files | **READY**. [All logs](pr2/README.md) |
| [PR 3](https://github.com/windtf/invexalign/pull/3), the verifier | `61b8c05b7389708ff181c810e3cf0fa1b4a3ae16c1f586068714f11055ddfb56` | `b56f3b99bc4f0a81fb7b9b7f3a41976812b4a25efbd2852aac7a6899ccc97da5` | `15078a08`, the head of PR 2 | **READY**. [All logs](pr3/README.md) |
| [PR 4](https://github.com/windtf/invexalign/pull/4), the coverage | `68883db19e65218577cbbeac79a3f44f4a478938fa10809b9dfcca751291bd65` | `3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34` | `74a7285a`, the head of PR 3, with the third review and its follow-up | **READY**. [All logs](pr4/README.md) |

| Gate | Decision | First thing in the way | Conditions with a test | Comparisons proved |
| --- | --- | --- | --- | --- |
| A, existing behaviour | OPEN | `make parity-release` does not exist yet, the program that joins the six decisions. All tests of this gate pass in the complete run of PR 4 | 18 of 18 |  |
| B, the 20 public comparisons | OPEN | All 20 have a proof by the present version that counts, and `make parity-release`, which decides, does not exist yet | 4 of 4 | 20 of 20 |
| C, the 59 comparisons of the paper | OPEN | All 59 have a proof by the present version that counts, `s351-gcc` as well, and `make parity-release`, which decides, does not exist yet | 6 of 6 | 59 of 59 |
| D, everything that the original supports | OPEN | 10.1.1 to 10.1.5 have no test: the frozen list of what the original supports is not in any of these pull requests | 0 of 5 |  |
| E, wider coverage | OPEN | E01 to E04 have no test: the wider cases are not in any of these pull requests | 0 of 4 |  |
| R, reliability and maintenance | OPEN | 18 of 134 conditions have no test. The first one that is due by M4 is 3.4.4: the ledger of the authors' checker has 44 of the 59 comparisons | 116 of 134 |  |

The last two columns come from `parity/report.json` in PR 4, and count what is in that commit.

## Every test and every attempt

| | R10 | R11 | R12 |
| --- | --- | --- | --- |
| PR 2 | [R10](pr2/final/review/R10.md) | [R11](pr2/final/review/R11.md) |  |
| PR 3 | [R10](pr3/final/review/R10.md) | [R11](pr3/final/review/R11.md) | [R12](pr3/final/review/R12.md) |
| PR 4 | [R10](pr4/final/review/R10.md) | [R11](pr4/final/review/R11.md) | [R12](pr4/final/review/R12.md) |

Each line on those pages is one test with one parameter: what was changed, what stayed as it was, what the old and the new code did, and the control that goes with it. The `.json` file next to a page has the full record, with the command, its exit status, and the digests of the files.

**The runs.** *Expected* is every run that was ever published under a name, whatever came out. *Newly run* are those that the repaired version made itself. Only these can count for it. [attempts.md](attempts.md) has a line for each of them.

| Series | Run by | Expected | Recovered | Checked | Rejected | Unavailable | Newly run | Proofs that hold | Differences that hold |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [`m3`](attempts.md#m3) | `d9bf3bb2` | 2 | 2 | 2 | 0 | 0 | 0 | 1 | 1 |
| [`m3b`](attempts.md#m3b) | `e786493f` | 2 | 2 | 2 | 0 | 0 | 0 | 1 | 1 |
| [`m3c`](attempts.md#m3c) | `f67422f6` | 2 | 2 | 2 | 0 | 0 | 2 | 1 | 1 |
| [`m4`](attempts.md#m4) | `80d92fc9` | 64 | 64 | 64 | 0 | 0 | 0 | 61 | 3 |
| [`m4b`](attempts.md#m4b) | `470a692a` | 64 | 64 | 64 | 0 | 0 | 0 | 61 | 3 |
| [`m4c`](attempts.md#m4c) | `1e2a2291` | 64 | 64 | 64 | 0 | 0 | 64 | 61 | 3 |

**From m3b to m3c.** Answers that are new: none. Answers that are lost: none.

**From m4 to m4c.** Answers that are new: none. Answers that are lost: none.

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
| `make parity-fetch` | on PR 4, brings the packed files of `m4`, `m4b` and `m4c` from their branches, each by its commit and its digest. The recheck does it, too |
| `make parity-recheck SERIES=m4` | the 64 runs that the review names, judged afresh (about 7 minutes) |
| `make parity-paper` | on PR 4, the runs of the 59 comparisons that do not count yet. After the ones here there are none |
| `.venv/bin/python parity/candidate.py check --series m3b --record --keep FOLDER` | the same for one series. It writes the record that names both versions, and keeps the reports and logs of all checks in a folder |
| `make parity-case CASE=s000-gcc` and `make parity-case CASE=s000-gcc VARIANT=wrong-lane` | the new runs for M3: the proof by induction, and the wrong lane that a second engine confirms |
| `make parity-report` | writes the report of the present version from the records |
| `.venv/bin/python parity/report.py --check` | the same, compared with the committed report. It changes nothing and fails if one number differs |

[runner/clean_run.py](runner/clean_run.py) makes a run like the ones here: a new container for each job, a fresh clone from GitHub, and then the steps of the workflow file of that commit.

