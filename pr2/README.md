# PR 2 at `372fc8d4`: the logs

Everything here is about [PR 2](https://github.com/windtf/invexalign/pull/2):

| | |
| --- | --- |
| Commit | `372fc8d4c0c8bde56ce0efbbb5a63ccd33fe5067969d9546cb3536e1e3a0c802` |
| Base | `815e4b4c47e70568e1c6949d9fc1fd23f56e01d12900d63223fd19750ce7ce0d`, `main` with PR 1 |
| The commit that the follow-up reviewed | `f344b72e355efe40bcfa344b7e31e4028cb013fae02e6605628310b34cfae70f` |
| The commit that the third review reviewed | `15078a081df42a4841ec1b334b2ec5ac5a62b245f91c2490aa5c47d0dbb4cf42` |
| Repair of A5a and A5b | `24974643c764c51071bcbf1e1d860f31d9770c777518c3f1919034b95984ac07` |
| Repair of A before that | `76938e7c68ec1d65404a3643196a6d420a69f325a614dc3e1fe46f9d2717824c` and `6c89342938f999b615adadef1ef9d10dccf0b9e20ee42b2762f330e9bea13cf5` |
| Checkout | a new clone from GitHub for each job, with no changed or extra file before the first step. After the last step the only one is `docs/benchmark.md` in the job `original-40`, where `make report` wrote down the times of its own run |

**The whole workflow passes on this commit, and A5a and A5b are closed here.** The tests for A1 to A5 are as they were, and they pass as well. A6, B and C belong to PR 3. No run of the 59 comparisons counts in this PR.

| What the follow-up asks for | What came out | Log |
| --- | --- | --- |
| Your program `check_sibling_replay.py`, unchanged | here status 0, with all ten controls and none of the 4 decisions wrong. On the reviewed commit status 1, with 4 of 4 wrong | [here](final/logs/follow-up/03-the-script-of-the-follow-up-unchanged-on-this-commit.log), [the reviewed commit in the same container](final/logs/follow-up/04-the-same-script-on-the-commit-that-was-reviewed.log), [the reviewed commit before the repair](../reviewed/script-on-f344b72e.txt) |
| `aligncheck replay "$BUNDLE/$FILE"`, with and without `--native`, on both files of each history | A5a ends with 2 and A5b with 1, for both files and in both modes. On the reviewed commit, `unconfirmed-1.json` of A5a and `counterexample.json` of A5b end with 0. Four histories are controls, and both commits end them as you require | [old and new side by side](replays.md), [log](final/logs/follow-up/05-the-replay-commands-of-the-follow-up-on-both-commits.log) |
| Permanent tests on genuine witnesses of `verify --native` | on the reviewed commit 66 of 92 tests fail, and here all 92 pass | [every test](final/review/A5.md), [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log) |
| The summary of the clean workflow for this exact head | every step of all seven jobs ended with status 0 | [summary.json](final/summary.json), [the same as a table](#final) |

| What the reviews before it ask for | What came out | Log |
| --- | --- | --- |
| Setup, Appendix A, fixtures, lint | all end with status 0 | [final](#final) |
| All tests | 3,416 ran, 3,416 passed, none was skipped. 1,530 seconds | [log](final/logs/verify/06-test.log), [each test with its time](final/tests.json), [JUnit](final/tests.xml), [the names that pytest collects](final/logs/verify/10-the-names-of-all-tests.log) |
| Each extra package in an environment of its own | status 0 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| The demonstration | status 0 | [log](final/logs/verify/08-run-the-demonstration.log) |
| The new and the committed bit-flip proofs, checked on a second system that has only Python and the solver | all four are accepted: 113, 89, 101 and 77 obligations hold | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| A1 to A5 of the third review | on the commit that it reviewed 69 of 81 tests fail, and here all 81 pass | [every test](final/review/A.md), [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log) |
| Your program of the third review, unchanged | status 0, with `--replay-only`. On the commit that it reviewed it ended with [status 1](../reviewed/script-on-15078a08.txt) | [log](final/logs/third-review/03-the-script-of-the-third-review-unchanged-for-this-pull-reque.log) |
| The five commands of A, native and not | on the intact witness 0, 0, 0, 0, 2. On each of five changed copies 1, 1, 1, 1, 1. On a copy with its original files back 0, 0, 0, 0, 2 | [log](final/logs/third-review/04-the-five-commands-of-finding-a-on-a-real-witness-and-on-chan.log) |
| R10 and R11 | on their old commit 31 of 65 and 50 of 56 tests fail, and here all pass. The program of the second review passes, too | [R10](final/review/R10.md), [R11](final/review/R11.md), [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log), [the program](final/logs/third-review/05-the-script-of-the-second-review-unchanged.log) |
| The findings of the first review that belong here | tests that fail on the old code, while all pass here: R1 80 of 98, R2 35 of 118, R3 19 of 22, R5 17 of 57, R6 23 of 86, R8 10 of 16, MOVSS 3 of 6 | [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log) |
| The project's own 40 cases | compared name by name, 40 of 40 give the outcome that they gave before this work | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log), [the runs](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| The import made again, P01 to P06, and the 59 comparisons with the tool as it was before | no difference | [import](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log), [P01 to P06](final/logs/import/04-p01-to-p06-test-by-test.log), [the 59](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |

## What decides now

`aligncheck replay` gets one file. It works out from the file in which state both functions start, and gathers every other file of the bundle with the same start (`same_start` for both functions). What the files, the tests and the rows are called and in which order they stand changes nothing.

| What the command finds in any of these files | Exit status | What it names |
| --- | --- | --- |
| A record that does not agree with itself, or with another file about the same input. This holds even if every engine gives the right output today | 1 | the file, the engine, the function, the field and both values |
| A conflict that is on record as one | 2, and 1 if the chosen file claims that the difference is confirmed | the file, the engine, the function and both values |
| A start that nobody can work out, so that the file could be about this input | 3 | the file and what is wrong with it |
| An engine that was really skipped | it changes nothing | |

I looked for neighbours of your two cases and closed those that I found. They have tests as well: a file whose argument and register name two different inputs, a file of the old format that leaves out an unused register, two files with different outputs or first differences, a wrong list of loads that only a run today can refute, and `result.json` with other words about the file than the file itself has.

## Test by test

[A5.md](final/review/A5.md) and [A.md](final/review/A.md) have one line for each test and parameter, and [A5.json](final/review/A5.json) and [A.json](final/review/A.json) the full record: the commands and their exit statuses, what was changed and what stayed as it was, both starts, the rows of the changed file, what was expected, which control goes with it, what the old and the new code did, and the digests of the case file, both programs and the evidence. [handoff.json](../handoff.json) has the same rows in the words of the review.

On a reviewed commit the tests are today's, put into its unpacked source. Nothing else is added there.

The reviewed commit refused 8 of the changed copies already. They stay as controls:

- 4 of them: every check runs the lifted code again and holds each entry of its row against the new run (`confirm.retold`, which `replay.rerun` calls), and the entry `independent` was another one.
- 2 of them: every check runs the lifted code again and compares what each side leaves behind with the output on record (`replay.rerun`), and that one lacked a value.
- 2 of them: a conflict on record was an objection in `confirm.recorded`, whatever the label beside it said.

To repeat them in a checkout: `make review FINDING="A A5"`.


## Where it ran

Ubuntu 24.04.5 LTS in new containers, on Linux 6.18.44 with an Intel Xeon at 2.10 GHz, three of its four cores, and 16 GB of memory. Python 3.12.3, clang, lld and llvm 18.1.3, GCC 13.3.0, qemu-user 8.2.2, Unicorn 2.1.4, Bitwuzla 0.11.1. Processes can be watched (`ptrace`), and the debug registers work. [The log](final/logs/verify/09-what-this-job-ran-on.log) has all packages with their versions, the processor's features and what the kernel allows.

| | SHA-256 |
| --- | --- |
| `requirements.lock` | `17a5221b2fed21b9fe51f08b3d2ee7c31d86a5f6fc4bf0c5de025f84fa08d814` |
| The program Bitwuzla 0.11.1 | `050b8eaa325a867150b0f0a357aa8c18f38e6dc379862bcc9c05e1aa53cc7e33` |

All steps of the workflow up to its tests ran with nothing else on their three cores. Meanwhile tests for PRs 3 and 4 ran on the fourth. After that, the new runs of `s000-gcc` for PR 3 shared the three cores for some minutes. The jobs beside the workflow (the reviews, the 40 cases, the import and the commands of both reviews) came last and ran side by side, at first on three cores and then on all four, together with work for PRs 3 and 4. This is the only complete run of this commit. The one of `f344b72e` is in [the history of this branch](https://github.com/windtf/invexalign/tree/87cfd32ed0a7fb7b87223ce7bdf4cfd35d47ea43f9bda41f188d74a3a32c0a83/pr2).

## How it differs from GitHub's own run

GitHub has not run any step of PR 2, because it refuses to start jobs until the account's billing is settled. So [clean_run.py](../runner/clean_run.py) reads the workflow of the commit and runs every step of it as it stands. These things are different:

- The machines are containers on one computer, made from `ubuntu:24.04` with what [this](../runner/Dockerfile) and [this file](../runner/Dockerfile.plain) add. They share the kernel of that computer.
- Ubuntu's packages come over HTTPS through a proxy, and an artifact is a folder that is copied from one job to the next.
- After a step that fails, the later ones still run.
- The steps marked "added" are not in the workflow. They say what the job ran on and what the reviews ask for on top.

### final

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 13.0 | [log](final/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 29.1 | [log](final/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.1 | [log](final/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 3.4 | [log](final/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.2 | [log](final/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 1530.3 | [log](final/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 0 | 92.1 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 0 | 88.7 | [log](final/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 1.5 | [log](final/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 13.2 | [log](final/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.3 | [log](final/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 25.9 | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.1 | [log](final/logs/recheck/03-what-this-job-ran-on.log) |
| `review` | Install the compiler and the AArch64 emulator (added) | 0 | 22.9 | [log](final/logs/review/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review` | Install the pinned packages and Bitwuzla (added) | 0 | 42.0 | [log](final/logs/review/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review` | Every finding on the code that had the fault and on this revision (added) | 0 | 1504.8 | [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 11.3 | [log](final/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 37.3 | [log](final/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 269.0 | [log](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 3.1 | [log](final/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 44.6 | [log](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | The report agrees with the records (added) | 0 | 7.8 | [log](final/logs/import/06-the-report-agrees-with-the-records.log) |
| `import` | The reference runs that are still pending (added) | 0 | 0.2 | [log](final/logs/import/07-the-reference-runs-that-are-still-pending.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 14.6 | [log](final/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 39.3 | [log](final/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 1457.4 | [log](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.4 | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |
| `third-review` | Install the compiler and the AArch64 emulator (added) | 0 | 20.6 | [log](final/logs/third-review/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `third-review` | Install the pinned packages and Bitwuzla (added) | 0 | 49.0 | [log](final/logs/third-review/02-install-the-pinned-packages-and-bitwuzla.log) |
| `third-review` | The script of the third review, unchanged, for this pull request (added) | 0 | 0.4 | [log](final/logs/third-review/03-the-script-of-the-third-review-unchanged-for-this-pull-reque.log) |
| `third-review` | The five commands of finding A on a real witness and on changed copies (added) | 0 | 39.5 | [log](final/logs/third-review/04-the-five-commands-of-finding-a-on-a-real-witness-and-on-chan.log) |
| `third-review` | The script of the second review, unchanged (added) | 0 | 0.8 | [log](final/logs/third-review/05-the-script-of-the-second-review-unchanged.log) |
| `follow-up` | Install the compiler and the AArch64 emulator (added) | 0 | 19.6 | [log](final/logs/follow-up/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `follow-up` | Install the pinned packages and Bitwuzla (added) | 0 | 42.4 | [log](final/logs/follow-up/02-install-the-pinned-packages-and-bitwuzla.log) |
| `follow-up` | The script of the follow-up, unchanged, on this commit (added) | 0 | 1.1 | [log](final/logs/follow-up/03-the-script-of-the-follow-up-unchanged-on-this-commit.log) |
| `follow-up` | The same script on the commit that was reviewed (added) | 0 | 0.9 | [log](final/logs/follow-up/04-the-same-script-on-the-commit-that-was-reviewed.log) |
| `follow-up` | The replay commands of the follow-up on both commits (added) | 0 | 31.4 | [log](final/logs/follow-up/05-the-replay-commands-of-the-follow-up-on-both-commits.log) |

`final/artifacts.tar.xz`: 818,684 bytes, SHA-256 `379444941a44413a4286af355335dd3daf60e194778fd4a4cede02ce4f1939de`

`final/tests.xml`: 1,987,557 bytes, SHA-256 `b69aea2cd65d9c093faa6094b4641dc21e3a41d7941c8702e14668c58d29ac51`

`final/tests.json`: 478,813 bytes, SHA-256 `00b5f28ad5ed6b179f683de89b29f1c596b80b15df9363198d3269ba42648c2d`

`final/summary.json`: 37,463 bytes, SHA-256 `0b7d9cddbaf54cea5f73424293a9f48dd040c4bc7d9c31278be23df2f5464034`

## Do it again

    runner/quiet.sh pr2 372fc8d4c0c8bde56ce0efbbb5a63ccd33fe5067969d9546cb3536e1e3a0c802 \
        815e4b4c47e70568e1c6949d9fc1fd23f56e01d12900d63223fd19750ce7ce0d \
        pr2-follow-up.json verify,recheck review,third-review,follow-up original-40 import

It needs Docker and the two images from the files in [runner](../runner). [quiet.sh](../runner/quiet.sh) starts [clean_run.py](../runner/clean_run.py) for one group of jobs after another. It skips a job that has its record already, so groups can also run next to each other, as they did here. [pr2-follow-up.json](../runner/pr2-follow-up.json) has the jobs beside the workflow.
