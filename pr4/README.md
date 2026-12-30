# PR 4 at `3e15b67d`: the logs

Everything here is about [PR 4](https://github.com/windtf/invexalign/pull/4):

| | |
| --- | --- |
| Commit | `3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34` |
| Base | `74a7285ac60d8b511af069b956f00ddb17b7229d02fce686f31b1cf753b53e69`, the head of PR 3 |
| The commit that was reviewed | `68883db19e65218577cbbeac79a3f44f4a478938fa10809b9dfcca751291bd65` |
| Repair of R10, R11 and R12 | the merge `54c817790c6f6f414a7032c9878fa05e743a63039b31d021a77e199c0c4b2a5c`, and `e0cfb44cdad7dde0a8d6540aba43a443174957798ce3e100b1e5197cb9dd077d` for the runs of earlier versions |
| Repair of A, B and C, from the third review | the merges `b1b69a73aeaa1c1bef0b0c7a197e9bb2b8d76d3384f5aa209b5136b5de1e80a1` and `a6a5b004136382455e8498826c9032ac24edf1b1c99ade5ac705ae403e9db886` |
| Repair of A5a and A5b, from its follow-up | the merge `57e1a64bf53bb1f7eafedde0a79f7188e8367c65f208e34d40b220dde9d53a69` |
| Repair of B-CLAIM, one more fault like B, which is in no review | `031d813f9fe533435a00e433aa41d7958cbafd9157318f86090d0c3a2e50c7e4` |
| The commit that ran the 59 comparisons | `1e2a22915f987027a359a0b5107b352471bfa2c12780a31d5de88f8012654346` |
| Checkout | a new clone from GitHub for each job, with no changed or extra file before the first step. After the last step, `docs/benchmark.md` differs in the job `original-40`, where `make report` wrote down the times of its own run. So do the eight files of `parity/validated` in the job `records`, which made its own record of each check. They differ from the committed ones only in the commit that checked and in the time |

**The whole workflow passes on this commit. R10, R11 and R12 are closed here, also for what this PR adds: AVX, signals, packed files on another branch, and claims that stay open. So are A, B and C of the third review, and A5a and A5b of its follow-up.** One more saved answer gave credit in this PR. No review names it. It turned up while this page was being made, and [its repair](#one-more-saved-answer-that-gave-credit) is here as well. The repaired version has run all 59 comparisons and the five variants again. All 59 are proved, with the same standard limits for each, and two fresh checks accept every proof. The runs that were reviewed still hold, and are counted apart. One of the 13 jobs, which repeats the tests of R10 to R12, failed at first, because the machine was too busy for one question of the solver. By itself it passed, and [both logs are here](#how-it-differs-from-githubs-own-run).

| What the review asks for | What came out | Log |
| --- | --- | --- |
| Setup, Appendix A, fixtures, lint | all end with status 0 | [final](#final) |
| All tests | 6,007 ran, 6,007 passed, none was skipped. 4,107 seconds | [log](final/logs/verify/06-test.log), [each test with its time](final/tests.json), [JUnit](final/tests.xml), [the names that pytest collects](final/logs/verify/10-the-names-of-all-tests.log) |
| Each extra package in an environment of its own | status 0 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| The demonstration of the tool | status 0 | [log](final/logs/verify/08-run-the-demonstration.log) |
| The new and the committed bit-flip proofs, checked on a second system that has only Python and the solver | all four are accepted: 119, 89, 101 and 77 obligations hold | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| R10 | on the reviewed commit 72 of 132 tests fail, and here all 132 pass | [every test](final/review/R10-M4.md), [log](final/logs/review-second/03-the-findings-of-the-second-review-on-the-reviewed-pr-4-and-o.log) |
| R11 | on the reviewed commit 70 of 79 tests fail, and here all 79 pass | [every test](final/review/R11-M4.md), [log](final/logs/review-second/03-the-findings-of-the-second-review-on-the-reviewed-pr-4-and-o.log) |
| R12 | on the reviewed commit 41 of 58 tests fail, and here all 58 pass | [every test](final/review/R12-M4.md), [log](final/logs/review-second/03-the-findings-of-the-second-review-on-the-reviewed-pr-4-and-o.log) |
| A, B and C, and A5a and A5b, for what only this PR has: AVX, signals, open claims, and packed files on another branch | on the PR 4 before each repair 16 of 20, 2 of 5 and 25 of 35 tests fail, and here all pass. For C there is nothing that only this PR has | [A](final/review/A-M4.md), [B](final/review/B-M4.md), [A5](final/review/A5-M4.md), [log](final/logs/review-later/03-the-later-findings-on-the-pr-4-that-came-before-their-repair.log) |
| B-CLAIM, the fault that no review names | on this PR before the repair, `1f89bfed`, 11 of 17 tests fail, and here all 17 pass | [every test](final/review/B-CLAIM.md), [log](final/logs/review-later/03-the-later-findings-on-the-pr-4-that-came-before-their-repair.log) |
| All findings as in PRs 1 to 3, and those of the first review that are repaired here | tests that fail on the old code: A 69 and 69 of 81, B 37 of 70, C 5 of 13, A6 2 of 5, R1 80 of 98, R2 35 of 118, R3 19 of 22, R4 13 of 15, R5 17 of 57, R6 23 of 86, R7 18 of 33, R8 10 of 16, R10 31 and 31 of 65, R11 50 and 50 of 56, R12 31 of 49, MOVSS 3 of 6. These were repaired in an earlier pull request. So the old code is compared with the commit that has the repair, and all pass there. In their present form these tests are among those of the second row. The others are compared with this commit. On the old code A5 66 of 92, R8-AVX 6 of 8 and R9 14 of 19 tests fail, and here all pass | [the first review](final/logs/review-first/03-the-findings-of-the-first-review-on-the-code-that-had-the-fa.log), [R10 to R12](final/logs/review-r/03-r10-r11-and-r12-as-in-prs-2-and-3-on-the-code-that-had-the-f.log), [A and A5](final/logs/review-a/03-a-and-its-follow-up-as-in-pr-2-on-the-code-that-had-the-faul.log), [A6, B and C](final/logs/review-b/03-a6-b-and-c-as-in-pr-3-on-the-code-that-had-the-fault-and-on-.log) |
| Your three programs, unchanged | all end with status 0. The one of the follow-up gets [a small helper](https://github.com/windtf/invexalign/blob/3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34/tests/witness/on_this_version.py) here, because it uses two things from the inside of PR 2 that are different in PR 4. On `f344b72e` it prints the same with the helper and without it | [the second review](final/logs/third-review/05-the-script-of-the-second-review-unchanged.log), [the third](final/logs/third-review/03-the-script-of-the-third-review-unchanged-on-this-revision.log), [the follow-up](final/logs/follow-up/03-the-script-of-the-follow-up-unchanged-on-this-commit-with-th.log), [the follow-up on both old commits](final/logs/follow-up/04-the-same-on-the-pr-4-that-came-before-the-follow-up-and-on-t.log) |
| `aligncheck replay` on both files of each history of the follow-up, with and without `--native` | A5a ends with 2 and A5b with 1. On the PR 4 before the repair, the two files that you name end with 0 | [log](final/logs/follow-up/05-the-replay-commands-of-the-follow-up-on-both-commits.log) |
| The 64 published runs that were reviewed, judged again | all 64 are recovered, and all hold: 61 proofs and 3 differences | [log](final/logs/records/06-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| All 59 comparisons and the five variants, run by the repaired version | 61 proofs and 3 differences, one run each, and both checks accept every one | [below](#the-59-comparisons-run-again) |
| The project's own 40 cases | compared name by name, 40 of 40 give the outcome that they gave before this work | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |
| The import made again, P01 to P06, and the 59 comparisons with the tool as it was before | no difference | [import](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |

## The 64 runs that were reviewed, judged again

    make parity-recheck SERIES=m4

The packed files come from the branch `evidence/m4`, by the commit that a pinned inventory names, and each has to have the digest in the reviewed ledger. Then each run is judged in an empty folder by today's rules, in two new processes. The first lines of the output are the digests of the records, for comparison with section 5 of the review.

| Series | Run by | Expected | Recovered | Hold today | Rejected | Counts for this version |
| --- | --- | --- | --- | --- | --- | --- |
| `m3` | `d9bf3bb2` | 2 | 2 | 1 proof, 1 difference | none | no |
| `m3b` | `e786493f` | 2 | 2 | 1 proof, 1 difference | none | no |
| `m3c` | `f67422f6` | 2 | 2 | 1 proof, 1 difference | none | no |
| `m3d` | `d4869922` | 2 | 2 | 1 proof, 1 difference | none | no |
| `m3e` | `2acc7b68` | 2 | 2 | 1 proof, 1 difference | none | no, it counts in PR 3 |
| `m4`, the reviewed one | `80d92fc9` | 64 | 64 | 61 proofs, 3 differences | none | no |
| `m4b` | `470a692a` | 64 | 64 | 61 proofs, 3 differences | none | no |
| `m4c` | `1e2a2291` | 64 | 64 | 61 proofs, 3 differences | none | yes |

**What changed against the judgment of that day, and why.**

- *No verdict and no claim.* For each of the 64 runs, both checks of today give the verdict that the reviewed ledger has, and the same graph, the same claims and the same obligations. The checks of today look at the graph first, whatever a run says about it (R10).
- *Open claims stay open.* The memory safety of `strlen` lacks 27 obligations and that of `s122-llvm` lacks 6. The return of `strlen` lacks 2: no measure was found that falls in its loops. The theorem of the paper claims neither. The reviewed report said the same.
- *The rules have another digest,* `8a503105175d` instead of the one in the reviewed record, because the scripts that judge, keep and count runs belong to them, and R12, B and B-CLAIM changed these scripts.
- *The time of the check is another one,* of course. The old records keep theirs.
- *None of the 64 counts for the present version.* The repairs changed the source of the tool, and a run speaks for the version that made it. So all 64 went from "counts" to "holds, and belongs to an earlier version". That is the only change in eligibility, and it is the reason for the new series. `m4b` was the first of them. Then the repairs of A and A5 changed the source again, so it had the same fate, and `m4c` counts now.
- *A check of the programs needed a repair.* The lifter of this PR cuts code into fewer blocks than the one of PR 3, and evidence names blocks. So the runs of `m3`, `m3b` and `m3c` were accepted from their files and turned down from the programs. Since `e0cfb44c` a check begins a block wherever the saved function has one.

[attempts.md](../attempts.md#m4) has a line for each run, and says what each kind of check found.

**The two commands of the review for R12, in this clone.** The clone has never run a comparison. `collect` for `m4` leaves the ledger as it was, byte for byte, and `check` brings the 64 packed files from their branch and judges all of them ([log](final/logs/records/07-the-commands-of-the-review-for-r12-on-the-series-m4-in-this-.log)).

## The 59 comparisons, run again

It ran in a new container with a new clone of `1e2a22915f987027a359a0b5107b352471bfa2c12780a31d5de88f8012654346`, which froze the series `m4c` before the first run: the tool, the plan, the limits, the contracts and the programs. The clone had no attempt, no check and no ledger of this series. The source of the tool, the plan and the cases are the same in the commit of this page, so the runs count here. A test would fail if they were not (`tests/test_parity_candidate.py::test_the_runs_in_this_repository_are_judged_afresh`).

| Step | What came out | Log |
| --- | --- | --- |
| The clone before the first step | no attempt, no check and no ledger of this series | [log](evaluation/logs/evaluation/01-what-is-here-before-a-fresh-clone-and-no-attempt.log) |
| `parity/series.py check`, and the runs that are asked for | the frozen record fits the tool and the plan, and names 64 comparisons, each with the same limits | [log](evaluation/logs/evaluation/04-the-frozen-record-of-the-series-and-what-it-asks-for.log) |
| `candidate.py run --requested`, one comparison after another | 64 of 64 as expected, in 1,253 seconds with two checks for each | [log](evaluation/logs/evaluation/05-the-59-comparisons-and-the-five-variants-one-after-another.log) |
| Every launch, written down before the run began | 64 lines, each with the digest of the line before it | [log](evaluation/logs/evaluation/06-every-launch.log) |
| `make parity-collect`, which judges all of them again | 64 of 64 comparisons are settled | [log](evaluation/logs/evaluation/07-collect-the-runs.log) |
| The digests of the ledger, the checks and the packed files | 64 packed files | [log](evaluation/logs/evaluation/08-the-ledger-the-checks-and-the-packed-files.log) |

The ledger and the log of launches in the commit of this page are these files, byte for byte. The packed files are on the branch [`evidence/m4c`](https://github.com/windtf/invexalign/tree/evidence/m4c), 55 MB, and a pinned inventory has the commit of the branch and the digest of each file.

| | The reviewed runs, `m4` | The new runs, `m4c` |
| --- | --- | --- |
| Expected | 64: the 59 of the paper and five variants | the same 64 |
| Runs | one each | one each |
| `EQUIVALENT` | 61: all 59, and both `vdotr` with the returned sum | the same 61 |
| `DIFFERENT` | 3: `s000-gcc` with a wrong lane, both `vdotr` with a wrong sum | the same 3, with the same inputs |
| Obligations | 8,550, of which 8,517 hold | the same, for each run |
| Open | 27 and 2 for `strlen`, 6 for `s122-llvm`, all outside the theorem | the same |
| Abstract operations | four in both `s452` pairs | the same |

**From `m4` to `m4c`, no answer is new and none is lost.** The same holds for `m4b` between them. Only times differ. The 59 are the 20 public pairs, the other 38 that the paper proves, and `s351-gcc`, where the paper ran out of time. Its limit is the same as for all others, and was fixed before the run.

[attempts.md](../attempts.md#m4c) has a line for each run. [docs/parity.md](https://github.com/windtf/invexalign/blob/3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34/docs/parity.md) has a row for each comparison.

## One more saved answer that gave credit

A run counts only if the authors' claim follows from its proof. The solver had said so for each of the 59 case files, and `parity/transfer.json` keeps what it said. This file was enough. If somebody edited it, and then had the runs checked by the rules with the edited file, a proof that leaves out a count of 15 got the credit of the theorem. The report counted it, and no command ran the comparison again.

Now `judge.py` asks the solver itself, for each proof, about the two functions and the contract in the evidence. It was asked about all 177 proofs of the 59 comparisons from the three series of this PR, `m4`, `m4b` and `m4c`, and the authors' claim follows from every one. The five proofs of `s000-gcc` from PR 3 have an older version of the contract, and do not count here. The file can still keep a run from counting, but a yes in it gives no credit. The tests turn a true no into a yes in two ways, and ask each of the five consumers. One more test lists every file that a decision opens. There is no other saved answer among them.

## The findings, test by test

| Finding | One line for each test and parameter | The full record |
| --- | --- | --- |
| R10, on the reviewed PR 4 | [R10-M4.md](final/review/R10-M4.md) | [R10-M4.json](final/review/R10-M4.json) |
| R11, on the reviewed PR 4 | [R11-M4.md](final/review/R11-M4.md) | [R11-M4.json](final/review/R11-M4.json) |
| R12, on the reviewed PR 4 | [R12-M4.md](final/review/R12-M4.md) | [R12-M4.json](final/review/R12-M4.json) |
| A, on the PR 4 before the third review | [A-M4.md](final/review/A-M4.md) | [A-M4.json](final/review/A-M4.json) |
| B, on the PR 4 before the third review | [B-M4.md](final/review/B-M4.md) | [B-M4.json](final/review/B-M4.json) |
| A5a and A5b, on the PR 4 before the follow-up | [A5-M4.md](final/review/A5-M4.md) | [A5-M4.json](final/review/A5-M4.json) |
| B-CLAIM, on the PR 4 before its repair | [B-CLAIM.md](final/review/B-CLAIM.md) | [B-CLAIM.json](final/review/B-CLAIM.json) |

To repeat them in a checkout: `make review FINDING="R10-M4 R11-M4 R12-M4"` and `make review FINDING="A-M4 A5-M4 B-M4 B-CLAIM"`. `make review FINDING="R10 R11 R12 A A5 A6 B C"` repeats what the pages of PRs 2 and 3 show.


## Where it ran

Ubuntu 24.04.5 LTS in new containers, on Linux 6.18.44 with an Intel Xeon at 2.10 GHz, four cores, and 16 GB of memory. Python 3.12.3, clang, lld and llvm 18.1.3, GCC 13.3.0, qemu-user 8.2.2, Unicorn 2.1.4, Bitwuzla 0.11.1. Processes can be watched (`ptrace`), the debug registers work, and the processor has AVX2, BMI, FMA, F16C and POPCNT, which some tests need. [The log](final/logs/verify/09-what-this-job-ran-on.log) has all packages with their versions, the processor's features and what the kernel allows.

| | SHA-256 |
| --- | --- |
| `requirements.lock` | `17a5221b2fed21b9fe51f08b3d2ee7c31d86a5f6fc4bf0c5de025f84fa08d814` |
| The program Bitwuzla 0.11.1 | `050b8eaa325a867150b0f0a357aa8c18f38e6dc379862bcc9c05e1aa53cc7e33` |

## How it differs from GitHub's own run

GitHub has not run any step of PR 4, because it refuses to start jobs until the account's billing is settled. So [clean_run.py](../runner/clean_run.py) reads the workflow of the commit and runs every step of it as it stands. The differences are the ones that [PR 1's page](../pr1/README.md#how-it-differs-from-githubs-own-run) lists. The workflow file is the one that was reviewed for PR 4, and the one of PR 3.

While the job `verify` ran, small tests for later branches ran beside it a few times, with the lowest priority, so that the container's own work always came first. The other jobs came after the workflow, up to four next to each other. They shared the four cores with each other, and with work for later branches that again had a low priority. Three of them (`review-second`, `review-r` and `original-40`) had to start twice. At the first start, two clones used one folder on my machine, and the runner stopped before there was a container. So no step of these three had begun.

**One job failed, and I did it again.** `review-r` runs the tests of R10 to R12 on the commits that had the faults and on the repaired one, three versions at a time. In [its first run](final/failed/review-r-1/logs/03-r10-r11-and-r12-as-in-prs-2-and-3-on-the-code-that-had-the-f.log), one of the 65 tests for R10 failed on all three: `test_r10_5_the_writer_turns_down_what_is_no_proof[second-loops-historical-whole-a finished proof]`. This is a control. It checks an intact proof, and the solver did not answer one of its questions, `frame-e4-L`, within the 20 seconds that these tests allow. By itself that question takes less than two seconds of a core. But the job starts up to twelve solver processes, and with three other jobs next to it, it had about one core. The same test had passed in the job `verify`. So I ran the whole job again in a new container, with nothing beside it, and it passed. Both logs are here, and so are [the rows of the first run](final/failed/review-r-1/review/R10.json).

## All runs

| Run | Commit | What it was | How it ended |
| --- | --- | --- | --- |
| [evaluation-m4b](#evaluation-m4b) | `470a692a` | the 59 comparisons and the five variants for `m4b`, before the third review | 64 of 64 as expected. They no longer count, because the source has changed since |
| [evaluation](#evaluation) | `1e2a2291` | the same for `m4c`, from an empty folder | 64 of 64 as expected |
| [first-complete](#first-complete) | `0cbb03cc` | the whole workflow, the records, the first two reviews, the import and the 40 cases, before the third review | **verify, recheck, records, review-second, import and original-40 pass, with 5,619 of 5,619 tests. review-first failed,** as told below |
| [stopped](#stopped) | `1f89bfed` | the workflow, until B-CLAIM turned up | I stopped it. The job with the project's own 40 cases had passed |
| [final](#final) | `3e15b67d` | all of it on the commit of this page, with the third review and its follow-up | **all 13 jobs pass, 6,007 of 6,007 tests in the first of them. One job had to run twice** |

The run `evaluation-m4b` was over with its eight steps. Then the runner went on with the workflow of that commit. I stopped it after ten minutes, because the whole workflow belongs to the commit of this page. [What it had done until then](evaluation-m4b/interrupted/verify-1) is here as well, and nothing rests on it.

The run `first-complete` found a mistake in the command that shows the findings of the first review. This command runs the tests of R1, R3, R6 and MOVSS on the commit `722acaf6`, and the search there calls `itertools.batched` with an argument that only Python 3.13 has. Ubuntu 24.04 has Python 3.12, so the tests ended with a `TypeError` before they came to their point ([its log](first-complete/logs/review-first/03-the-other-findings-on-the-code-that-had-the-fault-and-on-the.log)). `tools/review.py` already gave an older Python this function for two other old commits. Now it does so for this one, and a test looks through all commits of the plan for such a call. A log counts only for its own commit, so every step has run again on the commit of this page.

The run `stopped` was the first try at all of it. While it went on I found B-CLAIM, so its commit could not be the last one. When I stopped it, 5,964 tests had run ([their log](stopped/interrupted/verify-1/06-test.log)), and one of them had failed: `tests/test_parity_frozen.py::test_the_old_tool_still_says_what_is_recorded`, for `paper_example`. This test asks the tool from before this work about the 59 comparisons, and expects its old words. That tool gives a question 20 seconds. Four workers and two other jobs shared four cores, and one question took longer. This version of the check asks the old tool again, twice at the most, if nothing but the time of a question ran out. In the run of this page it did not come to that. No other job ran beside this one, and the test passed after 21 seconds in all, so no question can have waited for 20.

### evaluation-m4b

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `evaluation` | What is here before: a fresh clone and no attempt (added) | 0 | 0.3 | [log](evaluation-m4b/logs/evaluation/01-what-is-here-before-a-fresh-clone-and-no-attempt.log) |
| `evaluation` | Install the compiler and the AArch64 emulator (added) | 0 | 13.3 | [log](evaluation-m4b/logs/evaluation/02-install-the-compiler-and-the-aarch64-emulator.log) |
| `evaluation` | Install the pinned packages and Bitwuzla (added) | 0 | 30.8 | [log](evaluation-m4b/logs/evaluation/03-install-the-pinned-packages-and-bitwuzla.log) |
| `evaluation` | The frozen record of the series, and what it asks for (added) | 0 | 0.9 | [log](evaluation-m4b/logs/evaluation/04-the-frozen-record-of-the-series-and-what-it-asks-for.log) |
| `evaluation` | The 59 comparisons and the five variants, one after another (added) | 0 | 1114.5 | [log](evaluation-m4b/logs/evaluation/05-the-59-comparisons-and-the-five-variants-one-after-another.log) |
| `evaluation` | Every launch (added) | 0 | 0.1 | [log](evaluation-m4b/logs/evaluation/06-every-launch.log) |
| `evaluation` | Collect the runs (added) | 0 | 154.9 | [log](evaluation-m4b/logs/evaluation/07-collect-the-runs.log) |
| `evaluation` | The ledger, the checks and the packed files (added) | 0 | 0.1 | [log](evaluation-m4b/logs/evaluation/08-the-ledger-the-checks-and-the-packed-files.log) |

`evaluation-m4b/summary.json`: 5,129 bytes, SHA-256 `212f9bfd7f12bf2e6a39ea69c6d8717d8602c260de674e156a19f3b021db2553`

### evaluation

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `evaluation` | What is here before: a fresh clone and no attempt (added) | 0 | 0.3 | [log](evaluation/logs/evaluation/01-what-is-here-before-a-fresh-clone-and-no-attempt.log) |
| `evaluation` | Install the compiler and the AArch64 emulator (added) | 0 | 10.8 | [log](evaluation/logs/evaluation/02-install-the-compiler-and-the-aarch64-emulator.log) |
| `evaluation` | Install the pinned packages and Bitwuzla (added) | 0 | 30.5 | [log](evaluation/logs/evaluation/03-install-the-pinned-packages-and-bitwuzla.log) |
| `evaluation` | The frozen record of the series, and what it asks for (added) | 0 | 0.9 | [log](evaluation/logs/evaluation/04-the-frozen-record-of-the-series-and-what-it-asks-for.log) |
| `evaluation` | The 59 comparisons and the five variants, one after another (added) | 0 | 1252.9 | [log](evaluation/logs/evaluation/05-the-59-comparisons-and-the-five-variants-one-after-another.log) |
| `evaluation` | Every launch (added) | 0 | 0.1 | [log](evaluation/logs/evaluation/06-every-launch.log) |
| `evaluation` | Collect the runs (added) | 0 | 613.0 | [log](evaluation/logs/evaluation/07-collect-the-runs.log) |
| `evaluation` | The ledger, the checks and the packed files (added) | 0 | 0.2 | [log](evaluation/logs/evaluation/08-the-ledger-the-checks-and-the-packed-files.log) |

`evaluation/summary.json`: 5,129 bytes, SHA-256 `30ab5c1dad1c18a9d63ca39a14a6d7fbd4bceb15285d4c373929cbae933c6b96`

### first-complete

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 12.7 | [log](first-complete/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 29.9 | [log](first-complete/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.1 | [log](first-complete/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 4.9 | [log](first-complete/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.2 | [log](first-complete/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 2638.3 | [log](first-complete/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 0 | 76.5 | [log](first-complete/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 0 | 44.8 | [log](first-complete/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 1.1 | [log](first-complete/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 10.4 | [log](first-complete/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.2 | [log](first-complete/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 18.5 | [log](first-complete/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.1 | [log](first-complete/logs/recheck/03-what-this-job-ran-on.log) |
| `records` | Install the compiler and the AArch64 emulator (added) | 0 | 21.6 | [log](first-complete/logs/records/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `records` | Install the pinned packages and Bitwuzla (added) | 0 | 30.1 | [log](first-complete/logs/records/02-install-the-pinned-packages-and-bitwuzla.log) |
| `records` | The report agrees with the records (added) | 0 | 7.4 | [log](first-complete/logs/records/03-the-report-agrees-with-the-records.log) |
| `records` | Get the packed files from the other branches, each by its commit and its digest (added) | 0 | 0.9 | [log](first-complete/logs/records/04-get-the-packed-files-from-the-other-branches-each-by-its-com.log) |
| `records` | Every published run, unpacked, judged afresh, and held against the record of the last check (added) | 0 | 468.5 | [log](first-complete/logs/records/05-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| `records` | The commands of the review for R12, on the series m4 in this clone (added) | 0 | 283.4 | [log](first-complete/logs/records/06-the-commands-of-the-review-for-r12-on-the-series-m4-in-this-.log) |
| `review-second` | Install the compiler and the AArch64 emulator (added) | 0 | 21.3 | [log](first-complete/logs/review-second/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-second` | Install the pinned packages and Bitwuzla (added) | 0 | 29.6 | [log](first-complete/logs/review-second/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-second` | The findings of the second review on the reviewed PR 4 and on this revision (added) | 0 | 2167.3 | [log](first-complete/logs/review-second/03-the-findings-of-the-second-review-on-the-reviewed-pr-4-and-o.log) |
| `review-first` | Install the compiler and the AArch64 emulator (added) | 0 | 12.5 | [log](first-complete/logs/review-first/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-first` | Install the pinned packages and Bitwuzla (added) | 0 | 27.5 | [log](first-complete/logs/review-first/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-first` | The other findings on the code that had the fault and on the revision with the repair (added) | 2 | 1931.0 | [log](first-complete/logs/review-first/03-the-other-findings-on-the-code-that-had-the-fault-and-on-the.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 9.9 | [log](first-complete/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 28.9 | [log](first-complete/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 170.3 | [log](first-complete/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 3.4 | [log](first-complete/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 36.4 | [log](first-complete/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | The report agrees with the records (added) | 0 | 7.7 | [log](first-complete/logs/import/06-the-report-agrees-with-the-records.log) |
| `import` | The reference runs that are still pending (added) | 0 | 0.1 | [log](first-complete/logs/import/07-the-reference-runs-that-are-still-pending.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 12.6 | [log](first-complete/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 27.3 | [log](first-complete/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 1598.1 | [log](first-complete/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.1 | [log](first-complete/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |

`first-complete/tests.xml`: 1,668,329 bytes, SHA-256 `f88f4cac1a1853667c1c4230c051d16714027a9ece78be18b6d3838c0dcb16ef`

`first-complete/tests.json`: 792,305 bytes, SHA-256 `6c409c7d606b3e007b559cd9c0c8cef4f7cd8d6b11c5862cbe47225a3b8d8032`

`first-complete/summary.json`: 23,715 bytes, SHA-256 `7a65fa3ff844beecd51a1bc8ca295a35735095aa6605f9455ceffdd7a4d5b571`

### stopped

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 16.3 | [log](stopped/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 28.3 | [log](stopped/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 2713.4 | [log](stopped/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.3 | [log](stopped/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |

`stopped/summary.json`: 2,775 bytes, SHA-256 `43f4d0ddb463292e9803f0a6792b62d9f22f29336f56fd2c19e3dcaee340487f`

### final

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 10.5 | [log](final/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 34.7 | [log](final/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.2 | [log](final/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 5.3 | [log](final/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.3 | [log](final/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 4106.7 | [log](final/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 0 | 84.3 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 0 | 49.1 | [log](final/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 1.7 | [log](final/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 11.7 | [log](final/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.2 | [log](final/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 20.3 | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.3 | [log](final/logs/recheck/03-what-this-job-ran-on.log) |
| `records` | Install the compiler and the AArch64 emulator (added) | 0 | 15.9 | [log](final/logs/records/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `records` | Install the pinned packages and Bitwuzla (added) | 0 | 42.3 | [log](final/logs/records/02-install-the-pinned-packages-and-bitwuzla.log) |
| `records` | The files that the second and the third review pin, against their digests (added) | 0 | 0.7 | [log](final/logs/records/03-the-files-that-the-second-and-the-third-review-pin-against-t.log) |
| `records` | The report agrees with the records (added) | 0 | 1273.0 | [log](final/logs/records/04-the-report-agrees-with-the-records.log) |
| `records` | Get the packed files from the other branches, each by its commit and its digest (added) | 0 | 4.7 | [log](final/logs/records/05-get-the-packed-files-from-the-other-branches-each-by-its-com.log) |
| `records` | Every published run, unpacked, judged afresh, and held against the record of the last check (added) | 0 | 1449.7 | [log](final/logs/records/06-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| `records` | The commands of the review for R12, on the series m4 in this clone (added) | 0 | 897.6 | [log](final/logs/records/07-the-commands-of-the-review-for-r12-on-the-series-m4-in-this-.log) |
| `review-second` | Install the compiler and the AArch64 emulator (added) | 0 | 17.1 | [log](final/logs/review-second/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-second` | Install the pinned packages and Bitwuzla (added) | 0 | 38.2 | [log](final/logs/review-second/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-second` | The findings of the second review on the reviewed PR 4 and on this revision (added) | 0 | 2568.0 | [log](final/logs/review-second/03-the-findings-of-the-second-review-on-the-reviewed-pr-4-and-o.log) |
| `review-later` | Install the compiler and the AArch64 emulator (added) | 0 | 15.9 | [log](final/logs/review-later/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-later` | Install the pinned packages and Bitwuzla (added) | 0 | 32.7 | [log](final/logs/review-later/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-later` | The later findings on the PR 4 that came before their repair, and on this revision (added) | 0 | 782.6 | [log](final/logs/review-later/03-the-later-findings-on-the-pr-4-that-came-before-their-repair.log) |
| `review-first` | Install the compiler and the AArch64 emulator (added) | 0 | 10.5 | [log](final/logs/review-first/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-first` | Install the pinned packages and Bitwuzla (added) | 0 | 35.1 | [log](final/logs/review-first/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-first` | The findings of the first review on the code that had the fault and on this revision (added) | 0 | 281.6 | [log](final/logs/review-first/03-the-findings-of-the-first-review-on-the-code-that-had-the-fa.log) |
| `review-r` | Install the compiler and the AArch64 emulator (added) | 0 | 15.9 | [log](final/logs/review-r/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-r` | Install the pinned packages and Bitwuzla (added) | 0 | 35.5 | [log](final/logs/review-r/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-r` | R10, R11 and R12 as in PRs 2 and 3, on the code that had the fault and on this revision (added) | 0 | 977.1 | [log](final/logs/review-r/03-r10-r11-and-r12-as-in-prs-2-and-3-on-the-code-that-had-the-f.log) |
| `review-a` | Install the compiler and the AArch64 emulator (added) | 0 | 19.0 | [log](final/logs/review-a/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-a` | Install the pinned packages and Bitwuzla (added) | 0 | 40.5 | [log](final/logs/review-a/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-a` | A and its follow-up as in PR 2, on the code that had the fault and on this revision (added) | 0 | 1893.7 | [log](final/logs/review-a/03-a-and-its-follow-up-as-in-pr-2-on-the-code-that-had-the-faul.log) |
| `review-b` | Install the compiler and the AArch64 emulator (added) | 0 | 15.1 | [log](final/logs/review-b/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-b` | Install the pinned packages and Bitwuzla (added) | 0 | 44.3 | [log](final/logs/review-b/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-b` | A6, B and C as in PR 3, on the code that had the fault and on this revision (added) | 0 | 4186.2 | [log](final/logs/review-b/03-a6-b-and-c-as-in-pr-3-on-the-code-that-had-the-fault-and-on-.log) |
| `third-review` | Install the compiler and the AArch64 emulator (added) | 0 | 17.1 | [log](final/logs/third-review/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `third-review` | Install the pinned packages and Bitwuzla (added) | 0 | 43.8 | [log](final/logs/third-review/02-install-the-pinned-packages-and-bitwuzla.log) |
| `third-review` | The script of the third review, unchanged, on this revision (added) | 0 | 1.3 | [log](final/logs/third-review/03-the-script-of-the-third-review-unchanged-on-this-revision.log) |
| `third-review` | The five commands of finding A on a real witness and on changed copies (added) | 0 | 35.9 | [log](final/logs/third-review/04-the-five-commands-of-finding-a-on-a-real-witness-and-on-chan.log) |
| `third-review` | The script of the second review, unchanged (added) | 0 | 1.2 | [log](final/logs/third-review/05-the-script-of-the-second-review-unchanged.log) |
| `follow-up` | Install the compiler and the AArch64 emulator (added) | 0 | 15.5 | [log](final/logs/follow-up/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `follow-up` | Install the pinned packages and Bitwuzla (added) | 0 | 38.9 | [log](final/logs/follow-up/02-install-the-pinned-packages-and-bitwuzla.log) |
| `follow-up` | The script of the follow-up, unchanged, on this commit, with the helper that hands it two things from PR 2 (added) | 0 | 1.7 | [log](final/logs/follow-up/03-the-script-of-the-follow-up-unchanged-on-this-commit-with-th.log) |
| `follow-up` | The same on the PR 4 that came before the follow-up, and on the reviewed PR 2 with the helper and without it (added) | 0 | 3.9 | [log](final/logs/follow-up/04-the-same-on-the-pr-4-that-came-before-the-follow-up-and-on-t.log) |
| `follow-up` | The replay commands of the follow-up on both commits (added) | 0 | 37.9 | [log](final/logs/follow-up/05-the-replay-commands-of-the-follow-up-on-both-commits.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 21.0 | [log](final/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 58.9 | [log](final/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 1647.2 | [log](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 4.3 | [log](final/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 43.0 | [log](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | The report agrees with the records (added) | 0 | 1118.9 | [log](final/logs/import/06-the-report-agrees-with-the-records.log) |
| `import` | The reference runs that are still pending (added) | 0 | 0.2 | [log](final/logs/import/07-the-reference-runs-that-are-still-pending.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 15.8 | [log](final/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 37.5 | [log](final/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 2234.2 | [log](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.2 | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |

Done again, with these logs of the first time:

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `review-r`, the first time | Install the compiler and the AArch64 emulator (added) | 0 | 18.4 | [log](final/failed/review-r-1/logs/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-r`, the first time | Install the pinned packages and Bitwuzla (added) | 0 | 43.9 | [log](final/failed/review-r-1/logs/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-r`, the first time | R10, R11 and R12 as in PRs 2 and 3, on the code that had the fault and on this revision (added) | 2 | 2749.1 | [log](final/failed/review-r-1/logs/03-r10-r11-and-r12-as-in-prs-2-and-3-on-the-code-that-had-the-f.log) |

`final/artifacts.tar.xz`: 1,172,828 bytes, SHA-256 `b8d9801a234830722f9a1230f407a74ff7f27c9871e56de55fcb99aee1d9f09e`

`final/tests.xml`: 4,586,509 bytes, SHA-256 `6957187f4f88937ec676019c00155889f95514ea350347ee0eee81d80b9f0ed4`

`final/tests.json`: 854,260 bytes, SHA-256 `8374b63408d9cfb49e585d9e31de925fabe13acc4e95917fe4e32abb8059ff52`

`final/summary.json`: 52,420 bytes, SHA-256 `92011a7d0516905df43942d4d53c0eb871edb36c336174988fb4d400a18a669f`

`final/failed/review-r-1/record.json`: 1,807 bytes, SHA-256 `5b40a3184fc13425c20bde4f979cefab34e296aae1a213be118090c645f613f5`

`final/failed/review-r-1/review/R10.json`: 216,959 bytes, SHA-256 `aa47495a2ce54dd7e6476c0e53de3754cdfa19199e7bc8e7714874d142f24832`

`final/failed/review-r-1/review/R11.json`: 414,421 bytes, SHA-256 `1b82da4bf80ad24329992019e326779bfcacbe16fd7a63548a518897a5d60569`

`final/failed/review-r-1/review/R12.json`: 359,599 bytes, SHA-256 `555cc24d063876972a6b4923cffeb0e532467ade1642058080eb38dfa800c0e4`

## Do it again

    runner/quiet.sh 3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34 \
        74a7285ac60d8b511af069b956f00ddb17b7229d02fce686f31b1cf753b53e69 \
        FOLDER runner/pr4-final.json verify,recheck review-second records review-r follow-up third-review review-first review-a import review-later original-40 review-b

It needs Docker and the two images from the files in [runner](../runner), as for [PR 2](../pr2/README.md#do-it-again). [pr4-final.json](../runner/pr4-final.json) has the jobs beside the workflow. The run of the 59 comparisons needs its own commit, which is `1e2a2291`, and [m4c.json](../runner/m4c.json). `runner/clean_run.py` made the run `final`, and `runner/fifth_version.py` the four before it. The later one can also do a failed job once more, and keeps what the first try left. The job `review-r` needed that. Each `summary.json` names the digest of the program that made it.
