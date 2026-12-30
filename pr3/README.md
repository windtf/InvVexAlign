# PR 3 at `74a7285a`: the logs

Everything here is about [PR 3](https://github.com/windtf/invexalign/pull/3):

| | |
| --- | --- |
| Commit | `74a7285ac60d8b511af069b956f00ddb17b7229d02fce686f31b1cf753b53e69` |
| Base | `372fc8d4c0c8bde56ce0efbbb5a63ccd33fe5067969d9546cb3536e1e3a0c802`, the head of PR 2 |
| The commit that was reviewed | `b56f3b99bc4f0a81fb7b9b7f3a41976812b4a25efbd2852aac7a6899ccc97da5` |
| Repair of A, and of A5a and A5b from the follow-up | in PR 2, and merged here |
| Repair of B | `6870f75013832346df2ee9adb2ab35888d5bc3544cc232e03c16c4540e29d33e` |
| Repair of C | `2ffb47c9f579739f328d87e8306b5953a4068bb81694f588f5418497c8525e4b` |
| Checkout | a new clone from GitHub for each job, with no changed or extra file before the first step. After the last step, `docs/benchmark.md` differs in the job `original-40`, where `make report` wrote down the times of its own run. So do the five files of `parity/validated` in the job `records`, which made its own record of each check. They differ from the committed ones only in the commit that checked and in the time |

**The whole workflow passes on this commit. A, B and C are closed here, and so is the follow-up: each of the groups has its tests, and each test ran with its trigger, its control and its evidence.** What this evidence supports is one genuine proof, `s000-gcc`, and one genuine difference, the same with a wrong lane. The 59 comparisons are in PR 4.

| What the review asks for | What came out | Log |
| --- | --- | --- |
| Setup, Appendix A, fixtures, lint | all end with status 0 | [final](#final) |
| All tests | 3,852 ran, 3,852 passed, none was skipped. 3,186 seconds | [log](final/logs/verify/06-test.log), [each test with its time](final/tests.json), [JUnit](final/tests.xml), [the names that pytest collects](final/logs/verify/10-the-names-of-all-tests.log) |
| Each extra package in an environment of its own | status 0 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| The demonstration of the tool | status 0 | [log](final/logs/verify/08-run-the-demonstration.log) |
| The new and the committed bit-flip proofs, checked on a second system that has only Python and the solver | all four are accepted: 119, 89, 101 and 77 obligations hold | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| A | on the reviewed commit 69 of 81 tests fail, and here all 81 pass | [every test](final/review/A.md), [log](final/logs/review-a/03-a-and-its-follow-up-on-the-code-that-had-the-fault-and-on-th.log) |
| A5a and A5b of the follow-up | on `f344b72e`, the PR 2 that it reviewed, 66 of 92 tests fail, and here all 92 pass | [every test](final/review/A5.md), [log](final/logs/review-a/03-a-and-its-follow-up-on-the-code-that-had-the-fault-and-on-th.log) |
| A6 | on the reviewed commit 2 of 5 tests fail, and here all 5 pass | [every test](final/review/A6.md), [log](final/logs/review-third/03-a6-b-and-c-on-the-code-that-had-the-fault-and-on-this-revisi.log) |
| B | on the reviewed commit 37 of 70 tests fail, and here all 70 pass | [every test](final/review/B.md), [log](final/logs/review-third/03-a6-b-and-c-on-the-code-that-had-the-fault-and-on-this-revisi.log) |
| C | on the reviewed commit 5 of 13 tests fail, and here all 13 pass | [every test](final/review/C.md), [log](final/logs/review-third/03-a6-b-and-c-on-the-code-that-had-the-fault-and-on-this-revisi.log) |
| Your program `check_saved_evidence.py`, unchanged | status 0 for all three findings. On the reviewed commit it ended with [status 1](../reviewed/script-on-b56f3b99.txt) | [log](final/logs/third-review/03-the-script-of-the-third-review-unchanged-for-this-pull-reque.log) |
| Your program `check_sibling_replay.py`, unchanged | status 0, with all ten controls. On `f344b72e` it ended with [status 1](../reviewed/script-on-f344b72e.txt) | [log](final/logs/follow-up/03-the-script-of-the-follow-up-unchanged-on-this-commit.log) |
| `aligncheck replay "$BUNDLE/$FILE"`, with and without `--native`, on both files of each history of the follow-up | A5a ends with 2 and A5b with 1, in both modes, and the four controls as you require | [next to the answers of `f344b72e`](replays.md), [log](final/logs/follow-up/05-the-replay-commands-of-the-follow-up-on-both-commits.log) |
| The five commands of A, native and not | on the intact witness 0, 0, 0, 0, 2. On each of five changed copies 1, 1, 1, 1, 1. On a copy with its original files back 0, 0, 0, 0, 2 | [log](final/logs/third-review/04-the-five-commands-of-finding-a-on-a-real-witness-and-on-chan.log) |
| R10, R11 and R12 | on their old commits 31 of 65, 50 of 56 and 31 of 49 tests fail, and here all pass. The program of the second review passes, too | [R10](final/review/R10.md), [R11](final/review/R11.md), [R12](final/review/R12.md), [the program](final/logs/third-review/05-the-script-of-the-second-review-unchanged.log) |
| The findings of the first review that belong here | tests that fail on the old code, while all pass here: R1 80 of 98, R2 35 of 118, R3 19 of 22, R4 13 of 15, R5 17 of 57, R6 23 of 86, R8 10 of 16, MOVSS 3 of 6 | [log](final/logs/review-earlier/03-the-earlier-findings-on-the-code-that-had-the-fault-and-on-t.log) |
| The two published runs that were reviewed, judged again | both are recovered, and both hold | [log](final/logs/records/05-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| The M3 demonstration from an empty folder | a proof by induction, and a wrong lane that a second engine confirms | [below](#the-clean-demonstration) |
| The project's own 40 cases | compared name by name, 40 of 40 give the outcome that they gave before this work | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log), [the runs](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| The import made again, P01 to P06, and the 59 comparisons with the tool as it was before | no difference | [import](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log), [P01 to P06](final/logs/import/04-p01-to-p06-test-by-test.log), [the 59](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |

## The old runs, judged again

    make parity-recheck SERIES=m3c

This takes the packed file of each run out of Git, compares its digest with a pinned inventory, unpacks it into an empty folder, and judges it by today's rules, in two new processes. The first lines of its output are the digests of the records, for comparison with the ones in the review. `make parity-recheck` does the same for all five series. [The log](final/logs/records/05-every-published-run-unpacked-judged-afresh-and-held-against-.log) shows both.

| Series | Run by | Expected | Recovered | Hold today | Rejected | Counts for this version |
| --- | --- | --- | --- | --- | --- | --- |
| `m3` | `d9bf3bb2` | 2 | 2 | 1 proof, 1 difference | none | no |
| `m3b` | `e786493f` | 2 | 2 | 1 proof, 1 difference | none | no |
| `m3c`, the reviewed one | `f67422f6` | 2 | 2 | 1 proof, 1 difference | none | no |
| `m3d` | `d4869922` | 2 | 2 | 1 proof, 1 difference | none | no |
| `m3e` | `2acc7b68` | 2 | 2 | 1 proof, 1 difference | none | yes |

[attempts.md](../attempts.md) has a line for each run, with the version that made it and the one that checked it. **What changed and why:** no verdict and no claim. The digest of the rules is another one, because the scripts that judge and count belong to it and have changed. `m3c` no longer counts for the present version, because the repair of A changed the source of the tool. `m3d` ran after that repair, and the follow-up changed the source once more. So `m3e` has the two runs that count. No old file was changed, and the records of the earlier checks are still there, next to the new ones.

## What decides whether a run counts

| | Where it comes from | Why editing `parity/validated` cannot change it |
| --- | --- | --- |
| What the run had to be | `parity/series/SERIES.json`, frozen before the first run, with its digest in `parity/frozen.json` | another file, and pinned |
| Which runs there are | the log of the launches, and the inventory `parity/published/SERIES.json`, which is pinned as well | another file, and pinned |
| What the run left behind | the packed file. The inventory has its digest | the digest is compared each time |
| What this evidence shows | the judge, in the very process that needs the answer: two new processes of the checker, one without any package and one from the programs | nothing is read from a saved answer |
| Whether it counts | one function, `standing` in `parity/candidate.py`. The report, the score, `--pending`, `show` and the Make commands ask it | it holds the saved answer against the new one, names each field that differs, and goes by the new one |

The only part that `parity/validated` still has in the decision: without a record of a check by today's rules, a run does not count at all. So removing or damaging that file can take credit away, and never give any. [parity/README.md](https://github.com/windtf/InvVexAlign/blob/74a7285ac60d8b511af069b956f00ddb17b7229d02fce686f31b1cf753b53e69/parity/README.md#what-a-decision-goes-by) says the same at more length.

## The clean demonstration

It ran on commit `2acc7b68ef07b6ad82df315ce9958eaeeec636e4ac3462c1ee3d4d3ab6b25c8c`, which froze the series `m3e` before the first run. The source of the tool, the plan and the cases are the same in the commit of this page, so the runs count here. A test would fail if they were not (`tests/test_parity_candidate.py::test_the_runs_in_this_repository_are_judged_afresh`).

| Step | What came out | Log |
| --- | --- | --- |
| The clone before the first step | no attempt, no check and no ledger of this series | [log](demonstration/logs/demonstration/01-what-is-here-before-a-fresh-clone-and-no-attempt.log) |
| `make parity-case CASE=s000-gcc` | `EQUIVALENT`, 86 obligations over a graph with 3 nodes and 4 edges. It is an induction: the edge from the loop's node back to itself takes four rounds of the scalar loop for one round of the loop with vectors | [log](demonstration/logs/demonstration/05-s000-gcc-from-its-case-file.log) |
| `make parity-case CASE=s000-gcc VARIANT=wrong-lane` | `DIFFERENT`: byte 12 of `a` is 0x7c on the left and 0x7b on the right. Unicorn ran both programs and saw the same | [log](demonstration/logs/demonstration/06-the-same-with-one-wrong-lane.log) |
| Both once more, in new processes | both hold | [log](demonstration/logs/demonstration/07-what-each-run-shows-checked-once-more-by-new-processes.log) |
| The difference without an engine | exit status 2, not confirmed | [log](demonstration/logs/demonstration/08-the-difference-without-an-engine-stays-unconfirmed.log) |
| The proof without any package | accepted | [log](demonstration/logs/demonstration/09-the-proof-without-any-package.log) |
| V01 to V06, test by test | all pass | [log](demonstration/logs/demonstration/10-v01-to-v06-test-by-test.log) |
| `make parity-collect` | 2 of 2 comparisons are settled | [log](demonstration/logs/demonstration/11-collect-both-runs.log) |

## A, B and C, test by test

| Finding | One line for each test and parameter | The full record |
| --- | --- | --- |
| A | [A.md](final/review/A.md) | [A.json](final/review/A.json) |
| A5a and A5b | [A5.md](final/review/A5.md) | [A5.json](final/review/A5.json) |
| A6 | [A6.md](final/review/A6.md) | [A6.json](final/review/A6.json) |
| B | [B.md](final/review/B.md) | [B.json](final/review/B.json) |
| C | [C.md](final/review/C.md) | [C.json](final/review/C.json) |

Every test for A6, B and C types the real commands in a clone that is thrown away afterwards. For B, the record has the run that was chosen and the runs that were really started, with the intact answer, with the changed one, and after the original is back. For C it has the comparisons that were asked for, the known launches, the outcomes that were checked, and the comparisons without one. No score counts any run from these tests. [handoff.json](../handoff.json) has the same rows in the words of the review.

On the reviewed commit the tests are today's, put into its unpacked source. Nothing else is added there.

The reviewed commit refused 31 of the changed copies already. They stay as controls:

- 4 of them: every check runs the lifted code again and holds each entry of its row against the new run (`confirm.retold`, which `replay.rerun` calls), and the entry `independent` was another one.
- 2 of them: every check runs the lifted code again and compares what each side leaves behind with the output on record (`replay.rerun`), and that one lacked a value.
- 2 of them: a conflict on record was an objection in `confirm.recorded`, whatever the label beside it said.
- 2 of them: the check from the programs runs Unicorn again and holds each entry of its row against the new run (`confirm.retold`), and the entry `output` was another one.
- 11 of them: the audit judged each packed file afresh and compared the result with the record (`check` in `parity/candidate.py`), so it named the edit.
- 4 of them: each comparison then had the verdict that it should not have, and `judge.counts` gives no credit for that.
- 4 of them: `check` looked for every packed file on record and compared its digest (`history.packed`), held the ledger against the published inventory (`history.gather`), and `collect --lost` took only a run that had left nothing.
- 1 of them: `check` counted what was asked for before it looked at any run.
- 1 of them: `check` named each requested comparison that had no attempt.

To repeat them in a checkout: `make review FINDING="A A5 A6 B C"`.


## Where it ran

Ubuntu 24.04.5 LTS in new containers, on Linux 6.18.44 with an Intel Xeon at 2.10 GHz, four cores, and 16 GB of memory. Python 3.12.3, clang, lld and llvm 18.1.3, GCC 13.3.0, qemu-user 8.2.2, Unicorn 2.1.4, Bitwuzla 0.11.1. Processes can be watched (`ptrace`), and the debug registers work. [The log](final/logs/verify/09-what-this-job-ran-on.log) has all packages with their versions, the processor's features and what the kernel allows.

| | SHA-256 |
| --- | --- |
| `requirements.lock` | `17a5221b2fed21b9fe51f08b3d2ee7c31d86a5f6fc4bf0c5de025f84fa08d814` |
| The program Bitwuzla 0.11.1 | `050b8eaa325a867150b0f0a357aa8c18f38e6dc379862bcc9c05e1aa53cc7e33` |

The suite began with three cores to itself. Meanwhile the project's own 40 cases ran on the fourth one, next to tests for PR 4 with a low priority. As soon as the 40 cases had ended, the suite got the fourth core as well. The other jobs came after the workflow, up to four at a time, and shared all four cores. For 22 minutes near the end, the last one had a single core, because the new runs for PR 4 used the other three. This is the only complete run of this commit.

I stopped a first try after 23 % of its tests. It ran beside the last jobs of PR 2, and on that crowded machine one question of `tests/test_semantics.py::test_a_load_after_a_store_at_every_distance` to the solver ran out of its 60 seconds, once for each architecture. So the solver said `unknown`, and the test, which wants `unsat`, failed. In PR 2's complete run, the whole test took 14 and 18 seconds. Neither the test nor its limit has changed since. [The log of that try](crowded/06-test.log) is here, too.

## How it differs from GitHub's own run

GitHub has not run any step of PR 3, because it refuses to start jobs until the account's billing is settled. So [clean_run.py](../runner/clean_run.py) reads the workflow of the commit and runs every step of it as it stands. The differences are the ones that [PR 2's page](../pr2/README.md#how-it-differs-from-githubs-own-run) lists.

### demonstration

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `demonstration` | What is here before: a fresh clone and no attempt (added) | 0 | 0.3 | [log](demonstration/logs/demonstration/01-what-is-here-before-a-fresh-clone-and-no-attempt.log) |
| `demonstration` | Install the compiler and the AArch64 emulator (added) | 0 | 10.1 | [log](demonstration/logs/demonstration/02-install-the-compiler-and-the-aarch64-emulator.log) |
| `demonstration` | Install the pinned packages and Bitwuzla (added) | 0 | 35.3 | [log](demonstration/logs/demonstration/03-install-the-pinned-packages-and-bitwuzla.log) |
| `demonstration` | The frozen record of the series (added) | 0 | 0.6 | [log](demonstration/logs/demonstration/04-the-frozen-record-of-the-series.log) |
| `demonstration` | s000-gcc from its case file (added) | 0 | 18.0 | [log](demonstration/logs/demonstration/05-s000-gcc-from-its-case-file.log) |
| `demonstration` | The same with one wrong lane (added) | 0 | 11.9 | [log](demonstration/logs/demonstration/06-the-same-with-one-wrong-lane.log) |
| `demonstration` | What each run shows, checked once more by new processes (added) | 0 | 8.0 | [log](demonstration/logs/demonstration/07-what-each-run-shows-checked-once-more-by-new-processes.log) |
| `demonstration` | The difference without an engine stays unconfirmed (added) | 0 | 0.9 | [log](demonstration/logs/demonstration/08-the-difference-without-an-engine-stays-unconfirmed.log) |
| `demonstration` | The proof without any package (added) | 0 | 1.5 | [log](demonstration/logs/demonstration/09-the-proof-without-any-package.log) |
| `demonstration` | V01 to V06, test by test (added) | 0 | 57.7 | [log](demonstration/logs/demonstration/10-v01-to-v06-test-by-test.log) |
| `demonstration` | Collect both runs (added) | 0 | 17.6 | [log](demonstration/logs/demonstration/11-collect-both-runs.log) |
| `demonstration` | The launches, the ledger and the check (added) | 0 | 0.1 | [log](demonstration/logs/demonstration/12-the-launches-the-ledger-and-the-check.log) |

`demonstration/artifacts.tar.xz`: 8,422,588 bytes, SHA-256 `fbae4c57b33474c56b62f9d3a1f93c5ca18260485289f403ef4b556dd3fac58b`

`demonstration/summary.json`: 6,717 bytes, SHA-256 `e7cd41992803b12db49100e6289f663c1786fac2bd2a4fe8cf3c44a41d94330c`

### final

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 15.3 | [log](final/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 33.1 | [log](final/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.2 | [log](final/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 3.7 | [log](final/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.2 | [log](final/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 3185.8 | [log](final/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 0 | 72.1 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 0 | 40.3 | [log](final/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 0.8 | [log](final/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 9.9 | [log](final/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.2 | [log](final/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 19.3 | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.1 | [log](final/logs/recheck/03-what-this-job-ran-on.log) |
| `records` | Install the compiler and the AArch64 emulator (added) | 0 | 18.5 | [log](final/logs/records/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `records` | Install the pinned packages and Bitwuzla (added) | 0 | 37.4 | [log](final/logs/records/02-install-the-pinned-packages-and-bitwuzla.log) |
| `records` | The files that the second and the third review pin, against their digests (added) | 0 | 0.3 | [log](final/logs/records/03-the-files-that-the-second-and-the-third-review-pin-against-t.log) |
| `records` | The report agrees with the records (added) | 0 | 42.1 | [log](final/logs/records/04-the-report-agrees-with-the-records.log) |
| `records` | Every published run, unpacked, judged afresh, and held against the record of the last check (added) | 0 | 31.4 | [log](final/logs/records/05-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| `records` | The commands of the review for R12, on the series m3b in this clone (added) | 0 | 12.1 | [log](final/logs/records/06-the-commands-of-the-review-for-r12-on-the-series-m3b-in-this.log) |
| `review-r12` | Install the compiler and the AArch64 emulator (added) | 0 | 10.2 | [log](final/logs/review-r12/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-r12` | Install the pinned packages and Bitwuzla (added) | 0 | 30.3 | [log](final/logs/review-r12/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-r12` | R12 on the code that had the fault and on this revision (added) | 0 | 1736.8 | [log](final/logs/review-r12/03-r12-on-the-code-that-had-the-fault-and-on-this-revision.log) |
| `review-earlier` | Install the compiler and the AArch64 emulator (added) | 0 | 16.2 | [log](final/logs/review-earlier/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-earlier` | Install the pinned packages and Bitwuzla (added) | 0 | 35.2 | [log](final/logs/review-earlier/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-earlier` | The earlier findings on the code that had the fault and on this revision (added) | 0 | 1235.0 | [log](final/logs/review-earlier/03-the-earlier-findings-on-the-code-that-had-the-fault-and-on-t.log) |
| `review-a` | Install the compiler and the AArch64 emulator (added) | 0 | 12.9 | [log](final/logs/review-a/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-a` | Install the pinned packages and Bitwuzla (added) | 0 | 32.9 | [log](final/logs/review-a/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-a` | A and its follow-up on the code that had the fault and on this revision (added) | 0 | 1391.6 | [log](final/logs/review-a/03-a-and-its-follow-up-on-the-code-that-had-the-fault-and-on-th.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 12.9 | [log](final/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 34.6 | [log](final/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 356.0 | [log](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 7.5 | [log](final/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 47.3 | [log](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | The report agrees with the records (added) | 0 | 46.2 | [log](final/logs/import/06-the-report-agrees-with-the-records.log) |
| `import` | The reference runs that are still pending (added) | 0 | 4.6 | [log](final/logs/import/07-the-reference-runs-that-are-still-pending.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 35.2 | [log](final/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 119.2 | [log](final/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 2295.2 | [log](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.5 | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |
| `third-review` | Install the compiler and the AArch64 emulator (added) | 0 | 14.9 | [log](final/logs/third-review/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `third-review` | Install the pinned packages and Bitwuzla (added) | 0 | 32.3 | [log](final/logs/third-review/02-install-the-pinned-packages-and-bitwuzla.log) |
| `third-review` | The script of the third review, unchanged, for this pull request (added) | 0 | 0.9 | [log](final/logs/third-review/03-the-script-of-the-third-review-unchanged-for-this-pull-reque.log) |
| `third-review` | The five commands of finding A on a real witness and on changed copies (added) | 0 | 33.0 | [log](final/logs/third-review/04-the-five-commands-of-finding-a-on-a-real-witness-and-on-chan.log) |
| `third-review` | The script of the second review, unchanged (added) | 0 | 1.1 | [log](final/logs/third-review/05-the-script-of-the-second-review-unchanged.log) |
| `review-third` | Install the compiler and the AArch64 emulator (added) | 0 | 14.9 | [log](final/logs/review-third/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-third` | Install the pinned packages and Bitwuzla (added) | 0 | 31.0 | [log](final/logs/review-third/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-third` | A6, B and C on the code that had the fault and on this revision (added) | 0 | 3662.3 | [log](final/logs/review-third/03-a6-b-and-c-on-the-code-that-had-the-fault-and-on-this-revisi.log) |
| `follow-up` | Install the compiler and the AArch64 emulator (added) | 0 | 15.3 | [log](final/logs/follow-up/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `follow-up` | Install the pinned packages and Bitwuzla (added) | 0 | 60.3 | [log](final/logs/follow-up/02-install-the-pinned-packages-and-bitwuzla.log) |
| `follow-up` | The script of the follow-up, unchanged, on this commit (added) | 0 | 0.7 | [log](final/logs/follow-up/03-the-script-of-the-follow-up-unchanged-on-this-commit.log) |
| `follow-up` | The same script on the commit that was reviewed (added) | 0 | 0.9 | [log](final/logs/follow-up/04-the-same-script-on-the-commit-that-was-reviewed.log) |
| `follow-up` | The replay commands of the follow-up on both commits (added) | 0 | 26.7 | [log](final/logs/follow-up/05-the-replay-commands-of-the-follow-up-on-both-commits.log) |

`final/artifacts.tar.xz`: 903,708 bytes, SHA-256 `206d6855ab11369bd58de7d5b092c114751e4455f9172a677243820c3e09e642`

`final/tests.xml`: 3,117,190 bytes, SHA-256 `0062cab936f7cf9caa0c369411c403a13f938bdb73dabc7bfc8a262f5d292441`

`final/tests.json`: 544,987 bytes, SHA-256 `3aaedc9b7354838a40310a2f8ac63fccb3d0499e38431d994b25dc741559394b`

`final/summary.json`: 46,947 bytes, SHA-256 `6d5657fc41f3ecb8716cf01aeac220f22c353486daf663f7d35f22ef4a5f3942`

## Do it again

    runner/quiet.sh pr3 74a7285ac60d8b511af069b956f00ddb17b7229d02fce686f31b1cf753b53e69 \
        372fc8d4c0c8bde56ce0efbbb5a63ccd33fe5067969d9546cb3536e1e3a0c802 \
        pr3-follow-up.json verify,recheck original-40 review-r12,third-review,follow-up review-earlier,records review-a,review-third import

[quiet.sh](../runner/quiet.sh) and the images are the same as [for PR 2](../pr2/README.md#do-it-again). Here [chains.sh](../runner/chains.sh) ran four such groups next to each other after the workflow, so that the disk never had to hold more than five containers. [pr3-follow-up.json](../runner/pr3-follow-up.json) has the jobs beside the workflow. The demonstration needs its own commit, which is `2acc7b68`, and [pr3-demonstration-m3e.json](../runner/pr3-demonstration-m3e.json).
