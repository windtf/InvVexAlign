# PR 2 at `f344b72e`: the logs

Everything here is about [PR 2](https://github.com/windtf/invexalign/pull/2):

| | |
| --- | --- |
| Commit | `f344b72e355efe40bcfa344b7e31e4028cb013fae02e6605628310b34cfae70f` |
| Base | `815e4b4c47e70568e1c6949d9fc1fd23f56e01d12900d63223fd19750ce7ce0d`, `main` with PR 1 |
| The commit that was reviewed | `15078a081df42a4841ec1b334b2ec5ac5a62b245f91c2490aa5c47d0dbb4cf42` |
| Repair of A | `76938e7c68ec1d65404a3643196a6d420a69f325a614dc3e1fe46f9d2717824c` and `6c89342938f999b615adadef1ef9d10dccf0b9e20ee42b2762f330e9bea13cf5` |
| Checkout | a new clone from GitHub for each job, with no changed or extra file before the first step. After the last step the only one is `docs/benchmark.md` in the job `original-40`, where `make report` wrote down the times of its own run |

**The whole workflow passes on this commit, and A is closed here: each of the groups A1 to A5 has its tests, and each test ran with its trigger, its control and its evidence.** A6, B and C belong to PR 3. No run of the 59 comparisons counts in this PR.

| What the review asks for | What came out | Log |
| --- | --- | --- |
| Setup, Appendix A, fixtures, lint | all end with status 0 | [final](#final) |
| All tests | 3,321 ran, 3,321 passed, none was skipped. 1,496 seconds | [log](final/logs/verify/06-test.log), [each test with its time](final/tests.json), [JUnit](final/tests.xml), [the names that pytest collects](final/logs/verify/10-the-names-of-all-tests.log) |
| Each extra package in an environment of its own | status 0 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| The demonstration | status 0 | [log](final/logs/verify/08-run-the-demonstration.log) |
| The new and the committed bit-flip proofs, checked on a second system that has only Python and the solver | all four are accepted: 113, 89, 101 and 77 obligations hold | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| A | on the reviewed commit 69 of 81 tests fail, and here all 81 pass | [every test](final/review/A.md), [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log) |
| Your program, unchanged | status 0, with `--replay-only`. On the reviewed commit it ended with [status 1](../reviewed/script-on-15078a08.txt) | [log](final/logs/third-review/03-the-script-of-the-third-review-unchanged-for-this-pull-reque.log) |
| The five commands of A, native and not | on the intact witness 0, 0, 0, 0, 2. On each of five changed copies 1, 1, 1, 1, 1. On a copy with its original files back 0, 0, 0, 0, 2 | [log](final/logs/third-review/04-the-five-commands-of-finding-a-on-a-real-witness-and-on-chan.log) |
| R10 and R11 | on their old commit 31 of 65 and 50 of 56 tests fail, and here all pass. The program of the second review passes, too | [R10](final/review/R10.md), [R11](final/review/R11.md), [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log), [the program](final/logs/third-review/05-the-script-of-the-second-review-unchanged.log) |
| The findings of the first review that belong here | tests that fail on the old code, while all pass here: R1 80 of 98, R2 35 of 118, R3 19 of 22, R5 17 of 57, R6 23 of 86, R8 10 of 16, MOVSS 3 of 6 | [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log) |
| The project's own 40 cases | compared name by name, 40 of 40 give the outcome that they gave before this work | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log), [the runs](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| The import made again, P01 to P06, and the 59 comparisons with the tool as it was before | no difference | [import](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log), [P01 to P06](final/logs/import/04-p01-to-p06-test-by-test.log), [the 59](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |

## Finding A, test by test

[A.md](final/review/A.md) has one line for each test and parameter, and [A.json](final/review/A.json) the full record. The record says which group the test belongs to, the commands and their exit statuses, what was changed and what stayed as it was, which rows the changed witness had, what was expected, which control goes with it, what the old and the new code did, and the digests of the case file, both programs and the evidence. [handoff.json](../handoff.json) has the same rows in the words of the review.

On the reviewed commit the tests are today's, put into its unpacked source. Nothing else is added there.

The reviewed commit refused 8 of the changed copies already. They stay as controls:

- 4 of them: every check runs the lifted code again and holds each entry of its row against the new run (`confirm.retold`, which `replay.rerun` calls), and the entry `independent` was another one.
- 2 of them: every check runs the lifted code again and compares what each side leaves behind with the output on record (`replay.rerun`), and that one lacked a value.
- 2 of them: a conflict on record was an objection in `confirm.recorded`, whatever the label beside it said.

To repeat them in a checkout: `make review FINDING=A`.


## Where it ran

Ubuntu 24.04.5 LTS in new containers, on Linux 6.18.44 with an Intel Xeon at 2.10 GHz, three of its four cores, and 16 GB of memory. Python 3.12.3, clang, lld and llvm 18.1.3, GCC 13.3.0, qemu-user 8.2.2, Unicorn 2.1.4, Bitwuzla 0.11.1. Processes can be watched (`ptrace`), and the debug registers work. [The log](final/logs/verify/09-what-this-job-ran-on.log) has all packages with their versions, the processor's features and what the kernel allows.

| | SHA-256 |
| --- | --- |
| `requirements.lock` | `17a5221b2fed21b9fe51f08b3d2ee7c31d86a5f6fc4bf0c5de025f84fa08d814` |
| The program Bitwuzla 0.11.1 | `050b8eaa325a867150b0f0a357aa8c18f38e6dc379862bcc9c05e1aa53cc7e33` |

Both jobs of the workflow ran with nothing else on their three cores. Meanwhile single tests for PR 3 ran on the fourth. The jobs beside the workflow (the review, the 40 cases, the import and the commands of this review) came after it, and shared the cores with other tests at times. This is the only complete run of this commit.

## How it differs from GitHub's own run

GitHub has not run any step of PR 2, because it refuses to start jobs until the account's billing is settled. So [clean_run.py](../runner/clean_run.py) reads the workflow of the commit and runs every step of it as it stands. These things are different:

- The machines are containers on one computer, made from `ubuntu:24.04` with what [this](../runner/Dockerfile) and [this file](../runner/Dockerfile.plain) add. They share the kernel of that computer.
- Ubuntu's packages come over HTTPS through a proxy, and an artifact is a folder that is copied from one job to the next.
- After a step that fails, the later ones still run.
- The steps marked "added" are not in the workflow. They say what the job ran on and what the reviews ask for on top.

### final

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 14.3 | [log](final/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 31.4 | [log](final/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.2 | [log](final/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 3.4 | [log](final/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.2 | [log](final/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 1496.3 | [log](final/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 0 | 71.1 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 0 | 38.9 | [log](final/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 0.7 | [log](final/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 8.0 | [log](final/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.2 | [log](final/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 16.5 | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.1 | [log](final/logs/recheck/03-what-this-job-ran-on.log) |
| `review` | Install the compiler and the AArch64 emulator (added) | 0 | 9.2 | [log](final/logs/review/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review` | Install the pinned packages and Bitwuzla (added) | 0 | 27.1 | [log](final/logs/review/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review` | Every finding on the code that had the fault and on this revision (added) | 0 | 1060.6 | [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 19.6 | [log](final/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 58.1 | [log](final/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 210.3 | [log](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 2.9 | [log](final/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 38.0 | [log](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | The report agrees with the records (added) | 0 | 6.6 | [log](final/logs/import/06-the-report-agrees-with-the-records.log) |
| `import` | The reference runs that are still pending (added) | 0 | 0.1 | [log](final/logs/import/07-the-reference-runs-that-are-still-pending.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 14.0 | [log](final/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 26.8 | [log](final/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 1168.0 | [log](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.1 | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |
| `third-review` | Install the compiler and the AArch64 emulator (added) | 0 | 14.9 | [log](final/logs/third-review/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `third-review` | Install the pinned packages and Bitwuzla (added) | 0 | 60.8 | [log](final/logs/third-review/02-install-the-pinned-packages-and-bitwuzla.log) |
| `third-review` | The script of the third review, unchanged, for this pull request (added) | 0 | 0.5 | [log](final/logs/third-review/03-the-script-of-the-third-review-unchanged-for-this-pull-reque.log) |
| `third-review` | The five commands of finding A on a real witness and on changed copies (added) | 0 | 64.5 | [log](final/logs/third-review/04-the-five-commands-of-finding-a-on-a-real-witness-and-on-chan.log) |
| `third-review` | The script of the second review, unchanged (added) | 0 | 1.1 | [log](final/logs/third-review/05-the-script-of-the-second-review-unchanged.log) |

`final/artifacts.tar.xz`: 786,148 bytes, SHA-256 `bbb143a8e2c304052bba89e653d5d42b11bf02e5330d75df74b4967364212cf3`

`final/tests.xml`: 1,350,122 bytes, SHA-256 `018eed81d875464626cd5c9633a21136ec153dcb6483a5808c2885862fdd1791`

`final/tests.json`: 463,642 bytes, SHA-256 `300c149543e6b257a230e12cf32d54206c08d97a9f0d8ca72ca1f13a99abf407`

`final/summary.json`: 24,561 bytes, SHA-256 `2a607b5e79525a1a19fa6c8ba6850ac4192ff8cd8d6915a88bf9178bacb05d28`

## Do it again

    runner/quiet.sh pr2 f344b72e355efe40bcfa344b7e31e4028cb013fae02e6605628310b34cfae70f \
        815e4b4c47e70568e1c6949d9fc1fd23f56e01d12900d63223fd19750ce7ce0d \
        pr2-third.json verify,recheck review,original-40 import,third-review

It needs Docker and the two images from the files in [runner](../runner). [quiet.sh](../runner/quiet.sh) starts [clean_run.py](../runner/clean_run.py) for one group of jobs after another. [pr2-third.json](../runner/pr2-third.json) has the jobs beside the workflow.
