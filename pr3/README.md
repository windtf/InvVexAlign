# PR 3 at `b56f3b99`: the logs

Everything here is about [PR 3](https://github.com/windtf/invexalign/pull/3):

| | |
| --- | --- |
| Commit | `b56f3b99bc4f0a81fb7b9b7f3a41976812b4a25efbd2852aac7a6899ccc97da5` |
| Base | `15078a081df42a4841ec1b334b2ec5ac5a62b245f91c2490aa5c47d0dbb4cf42`, the head of PR 2 |
| The commit that was reviewed | `61b8c05b7389708ff181c810e3cf0fa1b4a3ae16c1f586068714f11055ddfb56` |
| Repair of R12 | `809f8f48a13b09adcc68d0fde73b4b882bbb68590af25933506d2490c230c27d`, and what came to light later in `2267796cda00037174e2742c8983a9df7c20103096779e06b4898056db760178`, `5a27e04d60925dc0520299b5a00827c038ecf5dd0f445e11952399f83abfac50` and `21b1531d4a3d8798a49d3d8333662f42a890b4a904471276ab0a4c8aa67d83cb` |
| Repair of R10 and R11 | in PR 2, and merged here |
| Checkout | a new clone from GitHub for each job, with no changed or extra file before the first step. After the last step, `docs/benchmark.md` differs in the job `original-40`, where `make report` wrote down the times of its own run, and so do the three files of `parity/validated` in the job `records`, which wrote its own record of each check |

**The whole workflow passes on this commit. R10, R11 and R12 are closed here: every row of the review has its tests, and each one ran with its trigger, its control and its evidence.** What this evidence supports is one genuine proof, `s000-gcc`, and one genuine difference, the same with a wrong lane. The 59 comparisons are in PR 4.

| What the review asks for | What came out | Log |
| --- | --- | --- |
| Setup, Appendix A, fixtures, lint | all end with status 0 | [final](#final) |
| All tests | 3,574 ran, 3,574 passed, none was skipped. 1,558 seconds | [log](final/logs/verify/06-test.log), [each test with its time](final/tests.json), [JUnit](final/tests.xml), [the names that pytest collects](final/logs/verify/10-the-names-of-all-tests.log) |
| Each extra package in an environment of its own | status 0 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| The demonstration of the tool | status 0 | [log](final/logs/verify/08-run-the-demonstration.log) |
| The new and the committed bit-flip proofs, checked on a second system that has only Python and the solver | all four are accepted: 119, 89, 101 and 77 obligations hold | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| R12 | on the reviewed commit 31 of 49 tests fail, two of them for another reason than a fault, and here all 49 pass | [every test](final/review/R12.md), [log](final/logs/review-r12/03-r12-on-the-code-that-had-the-fault-and-on-this-revision.log) |
| R10 | on the reviewed commit 31 of 65 tests fail, and here all 65 pass | [every test](final/review/R10.md), [log](final/logs/review-others/03-the-other-findings-on-the-code-that-had-the-fault-and-on-thi.log) |
| R11 | on the reviewed commit 50 of 56 tests fail, and here all 56 pass | [every test](final/review/R11.md), [log](final/logs/review-others/03-the-other-findings-on-the-code-that-had-the-fault-and-on-thi.log) |
| The findings of the first review that belong here | tests that fail on the old code, while all pass here: R1 80 of 98, R2 35 of 118, R3 19 of 22, R4 13 of 15, R5 17 of 57, R6 23 of 86, R8 10 of 16, MOVSS 3 of 6 | [log](final/logs/review-others/03-the-other-findings-on-the-code-that-had-the-fault-and-on-thi.log) |
| The two published runs that were reviewed, judged again | both are recovered, and both hold | [log](final/logs/records/04-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| The M3 demonstration from an empty folder | a proof by induction, and a wrong lane that a second engine confirms | [below](#the-clean-demonstration) |
| The project's own 40 cases | compared name by name, 40 of 40 give the outcome that they gave before this work | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |
| The import made again, P01 to P06, and the 59 comparisons with the tool as it was before | no difference | [import](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |

## The old runs, judged again

    make parity-recheck SERIES=m3b

This takes the packed file of each run out of Git, compares its digest with a pinned inventory, unpacks it into an empty folder, and judges it by today's rules, in two new processes. The first lines of its output are the digests of the records, for comparison with section 5 of the review. `make parity-recheck` does the same for all three series. [The log](final/logs/records/04-every-published-run-unpacked-judged-afresh-and-held-against-.log) shows both, and the review's own two commands for R12 in this clone: `collect` leaves the ledger as it was, byte for byte.

| Series | Run by | Expected | Recovered | Hold today | Rejected | Counts for this version |
| --- | --- | --- | --- | --- | --- | --- |
| `m3` | `d9bf3bb2` | 2 | 2 | 1 proof, 1 difference | none | no |
| `m3b`, the reviewed one | `e786493f` | 2 | 2 | 1 proof, 1 difference | none | no |
| `m3c` | `f67422f6` | 2 | 2 | 1 proof, 1 difference | none | yes |

[attempts.md](../attempts.md) has a line for each of them, and says what each kind of check found. **What changed and why:** no verdict and no claim. The digest of the rules is another one, because the scripts that judge and count belong to it and have changed. `m3b` no longer counts for the present version, because the repairs of R10 and R11 changed the source of the tool. The record of the new check names both versions.

## The clean demonstration

It ran on commit `f67422f6f1df76116e04e36c31c3da32b2d98096b0cf7764cf47207f5d96b2a9`, which froze the series `m3c` before the first run. The source of the tool, the plan and the cases are the same in the commit of this page, so the runs count here. A test would fail if they were not (`tests/test_parity_candidate.py::test_the_runs_in_this_repository_are_judged_afresh`).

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

## R10, R11 and R12, test by test

| Finding | One line for each test and parameter | The full record |
| --- | --- | --- |
| R10 | [R10.md](final/review/R10.md) | [R10.json](final/review/R10.json) |
| R11 | [R11.md](final/review/R11.md) | [R11.json](final/review/R11.json) |
| R12 | [R12.md](final/review/R12.md) | [R12.json](final/review/R12.json) |

To repeat them in a checkout: `make review FINDING="R10 R11 R12"`.

Every test for R12 types the real commands in a clone that is thrown away afterwards. Two kinds of tests are synthetic, and say so: for contrary answers the judge's answer about one run is replaced, because a sound tool never gives two contrary answers. No score counts any run from these tests.

## One test failed with Python 3.12 in the commit that was reviewed

`candidate.py run --pending NAME` was refused there, because Python 3.12 takes no name after an option in this place, and Python 3.13 does. The machine on which it was written has 3.13. Repaired in `809f8f48`.


## Where it ran

Ubuntu 24.04.5 LTS in new containers, on Linux 6.18.44 with an Intel Xeon at 2.10 GHz, three of its four cores, and 16 GB of memory. Python 3.12.3, clang, lld and llvm 18.1.3, GCC 13.3.0, qemu-user 8.2.2, Unicorn 2.1.4, Bitwuzla 0.11.1. Processes can be watched (`ptrace`), and the debug registers work. [The log](final/logs/verify/09-what-this-job-ran-on.log) has all packages with their versions, the processor's features and what the kernel allows.

| | SHA-256 |
| --- | --- |
| `requirements.lock` | `17a5221b2fed21b9fe51f08b3d2ee7c31d86a5f6fc4bf0c5de025f84fa08d814` |
| The program Bitwuzla 0.11.1 | `050b8eaa325a867150b0f0a357aa8c18f38e6dc379862bcc9c05e1aa53cc7e33` |

## How it differs from GitHub's own run

GitHub has not run any step of PR 3, because it refuses to start jobs until the account's billing is settled. So [clean_run.py](../runner/clean_run.py) reads the workflow of the commit and runs every step of it as it stands. The differences are the ones that [PR 1's page](../pr1/README.md#how-it-differs-from-githubs-own-run) lists. The workflow is the one of PR 2. The other jobs came after it: first the review's tests and the records, then the import and the 40 cases.

During the whole run, the fourth core worked as well. It ran tests and single commands for the later pull requests. The containers had the other three to themselves.

## All runs

| Run | Commit | What it was | How it ended |
| --- | --- | --- | --- |
| [demonstration](#demonstration) | `f67422f6` | the M3 demonstration from an empty folder | all steps pass |
| [final](#final) | `b56f3b99` | the whole workflow, the records, the review, the import and the 40 cases | **all pass, 3,574 of 3,574 tests, and both jobs of the workflow are green** |

On `f67422f6` itself, two of the tests for R12 fail: `test_r12_1_the_make_commands_do_the_same` and `test_r12_5_the_genuine_file_brings_the_credit_back`. As soon as `m3c` was frozen, `m3b` was no longer the series that the plan names. The code then compared it with the new plan and called the difference an error. `5a27e04d` repairs that: a series that the plan no longer names is a record of the past. The clean demonstration does not touch this code, so its result stands.

### demonstration

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `demonstration` | What is here before: a fresh clone and no attempt (added) | 0 | 0.2 | [log](demonstration/logs/demonstration/01-what-is-here-before-a-fresh-clone-and-no-attempt.log) |
| `demonstration` | Install the compiler and the AArch64 emulator (added) | 0 | 13.8 | [log](demonstration/logs/demonstration/02-install-the-compiler-and-the-aarch64-emulator.log) |
| `demonstration` | Install the pinned packages and Bitwuzla (added) | 0 | 30.7 | [log](demonstration/logs/demonstration/03-install-the-pinned-packages-and-bitwuzla.log) |
| `demonstration` | The frozen record of the series (added) | 0 | 0.5 | [log](demonstration/logs/demonstration/04-the-frozen-record-of-the-series.log) |
| `demonstration` | s000-gcc from its case file (added) | 0 | 14.2 | [log](demonstration/logs/demonstration/05-s000-gcc-from-its-case-file.log) |
| `demonstration` | The same with one wrong lane (added) | 0 | 7.9 | [log](demonstration/logs/demonstration/06-the-same-with-one-wrong-lane.log) |
| `demonstration` | What each run shows, checked once more by new processes (added) | 0 | 6.1 | [log](demonstration/logs/demonstration/07-what-each-run-shows-checked-once-more-by-new-processes.log) |
| `demonstration` | The difference without an engine stays unconfirmed (added) | 0 | 0.3 | [log](demonstration/logs/demonstration/08-the-difference-without-an-engine-stays-unconfirmed.log) |
| `demonstration` | The proof without any package (added) | 0 | 0.6 | [log](demonstration/logs/demonstration/09-the-proof-without-any-package.log) |
| `demonstration` | V01 to V06, test by test (added) | 0 | 34.5 | [log](demonstration/logs/demonstration/10-v01-to-v06-test-by-test.log) |
| `demonstration` | Collect both runs (added) | 0 | 4.8 | [log](demonstration/logs/demonstration/11-collect-both-runs.log) |
| `demonstration` | The launches, the ledger and the check (added) | 0 | 0.1 | [log](demonstration/logs/demonstration/12-the-launches-the-ledger-and-the-check.log) |

`demonstration/artifacts.tar.xz`: 5,420,632 bytes, SHA-256 `e3ab179e772050f0194fa3a8ac6a361f57c2890c9e34e5b88fccbdac9ef3cc51`

`demonstration/summary.json`: 6,677 bytes, SHA-256 `a596cb192512968f9faa9c53cb5a5a4bf707c5873e8e0ba5601929661783e4fe`

### final

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 14.5 | [log](final/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 29.4 | [log](final/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.1 | [log](final/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 3.4 | [log](final/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.2 | [log](final/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 1558.3 | [log](final/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 0 | 77.6 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 0 | 43.1 | [log](final/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 0.8 | [log](final/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 9.4 | [log](final/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.2 | [log](final/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 19.2 | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.1 | [log](final/logs/recheck/03-what-this-job-ran-on.log) |
| `records` | Install the compiler and the AArch64 emulator (added) | 0 | 14.5 | [log](final/logs/records/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `records` | Install the pinned packages and Bitwuzla (added) | 0 | 31.5 | [log](final/logs/records/02-install-the-pinned-packages-and-bitwuzla.log) |
| `records` | The report agrees with the records (added) | 0 | 7.0 | [log](final/logs/records/03-the-report-agrees-with-the-records.log) |
| `records` | Every published run, unpacked, judged afresh, and held against the record of the last check (added) | 0 | 19.7 | [log](final/logs/records/04-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| `records` | The commands of the review for R12, on the series m3b in this clone (added) | 0 | 6.1 | [log](final/logs/records/05-the-commands-of-the-review-for-r12-on-the-series-m3b-in-this.log) |
| `review-r12` | Install the compiler and the AArch64 emulator (added) | 0 | 13.6 | [log](final/logs/review-r12/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-r12` | Install the pinned packages and Bitwuzla (added) | 0 | 45.5 | [log](final/logs/review-r12/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-r12` | R12 on the code that had the fault and on this revision (added) | 0 | 1067.4 | [log](final/logs/review-r12/03-r12-on-the-code-that-had-the-fault-and-on-this-revision.log) |
| `review-others` | Install the compiler and the AArch64 emulator (added) | 0 | 11.0 | [log](final/logs/review-others/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review-others` | Install the pinned packages and Bitwuzla (added) | 0 | 36.3 | [log](final/logs/review-others/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review-others` | The other findings on the code that had the fault and on this revision (added) | 0 | 1020.0 | [log](final/logs/review-others/03-the-other-findings-on-the-code-that-had-the-fault-and-on-thi.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 13.6 | [log](final/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 32.9 | [log](final/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 175.6 | [log](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 2.9 | [log](final/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 32.0 | [log](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | The report agrees with the records (added) | 0 | 8.1 | [log](final/logs/import/06-the-report-agrees-with-the-records.log) |
| `import` | The reference runs that are still pending (added) | 0 | 0.1 | [log](final/logs/import/07-the-reference-runs-that-are-still-pending.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 14.0 | [log](final/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 32.1 | [log](final/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 844.9 | [log](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.1 | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |

`final/artifacts.tar.xz`: 793,272 bytes, SHA-256 `6ec438f7a8649d867975ee2166dd4b7d66628a2978a71731ad9a7c5eedf5b98f`

`final/tests.xml`: 1,024,339 bytes, SHA-256 `a91a70e501227fc74d533041bde513e1994e2a80030fbaf0a3e8462f19258c7b`

`final/tests.json`: 500,716 bytes, SHA-256 `8a07d1ce175de31f87f96041e44dfe4a465ebd08214168b059db89ffb53db483`

`final/summary.json`: 22,981 bytes, SHA-256 `5af331bd0aafb8e938184bc708fc44e92bff04ba926b05da161788294538b16e`

## Do it again

    runner/quiet.sh b56f3b99bc4f0a81fb7b9b7f3a41976812b4a25efbd2852aac7a6899ccc97da5 \
        15078a081df42a4841ec1b334b2ec5ac5a62b245f91c2490aa5c47d0dbb4cf42 \
        FOLDER runner/pr3-final.json verify,recheck review-r12,review-others,records import,original-40

It needs Docker and the two images from the files in [runner](../runner), as for [PR 2](../pr2/README.md#do-it-again). [pr3-final.json](../runner/pr3-final.json) has the jobs beside the workflow. The demonstration needs its own commit, which is `f67422f6`, and [pr3.json](../runner/pr3.json). `runner/third_version.py` made the demonstration, and `runner/fourth_version.py` the complete run. `runner/clean_run.py` is the present version.
