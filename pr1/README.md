# PR 1 at `d3211a49`: the logs

Everything here is about one commit of [PR 1](https://github.com/windtf/invexalign/pull/1):

| | |
| --- | --- |
| Commit | `d3211a49a25304331592a128f3675e40243de129216d1ee4830948813c92b4aa` |
| Base | `3c0375c129e2c1b26c59370b9be8ffba927670d3afd52e1197de93f0f39c2ae8`, the head of `main` |
| Checkout | a new clone from GitHub for each job, with no changed or extra file before the first step and none after the last |

**The whole workflow passes on it, and so does everything else that section 6 of the second review asks of PR 1.** What the evidence supports is the import. It does not complete the baseline: 15 of the 59 reference runs were still pending when this commit was made.

| What the review asks for | What came out | Log |
| --- | --- | --- |
| Setup, Appendix A, fixtures, lint | all end with status 0 | [complete](#complete) |
| All tests | 1,825 ran, 1,825 passed, none was skipped. 1,242 seconds | [log](complete/logs/verify/06-test.log), [each test with its time](complete/tests.json), [JUnit](complete/tests.xml), [the names that pytest collects](complete/logs/verify/09-the-names-of-all-tests.log) |
| The demonstration | status 0 | [log](complete/logs/verify/07-run-the-demonstration.log) |
| The new and the committed bit-flip proofs, checked on a second system that has only Python and the solver | all four are accepted, with 100, 76, 100 and 76 questions | [log](complete/logs/recheck/02-check-the-saved-proofs-again.log) |
| P01 to P06 | 32 tests, all pass | [log](import/logs/import/04-p01-to-p06-test-by-test.log) |
| R5 | on the reviewed commit `74224ece` 17 of 57 tests fail, and here all 57 pass | [log](import/logs/import/05-r5-on-the-reviewed-code-and-on-this-revision.log), and [each complaint](https://github.com/windtf/invexalign/blob/d3211a49a25304331592a128f3675e40243de129216d1ee4830948813c92b4aa/docs/review.json) |
| The project's own 40 cases | compared name by name, 40 of 40 give the outcome that they gave before this work | [log](first/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log), [the runs](first/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| The import made again | 84 files, 0 differ. 14 programs built again with the old compilers, 0 differ. 59 commands of the authors' scripts and 14 pinned files, no difference. 114 archived listings and 118 inputs of the reference, 0 problems | [log](import/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| The comparison with the tool as it was before | all 59 ran again and agree with the record | [log](import/logs/import/06-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| The report agrees with the records | "report: up to date" | [log](import/logs/import/07-the-report-agrees-with-the-records.log) |
| Pending reference runs | 15 of 59: `s452-gcc`, `s452-llvm`, `s453-gcc`, `s453-llvm`, `sum1d-gcc`, `sum1d-llvm`, `vdotr-gcc`, `vdotr-llvm`, `vpvpv-llvm`, `vpv-llvm`, `vpvts-gcc`, `vpvts-llvm`, `vpvtv-llvm`, `vtv-llvm`, `vtvtv-llvm` | [log](import/logs/import/08-the-reference-runs-that-are-still-pending.log) |

R10, R11 and R12 are not in this commit. The checker here refuses a bundle without an alignment, there is no watched run yet, and no ledger of the candidate. Those parts came with PRs 2 and 3.

## Where it ran

Ubuntu 24.04.5 LTS in new containers, on Linux 6.18.44 with an Intel Xeon at 2.10 GHz, three of its four cores, and 16 GB of memory. Python 3.12.3, clang, lld and llvm 18.1.3, GCC 13.3.0, qemu-user 8.2.2, Unicorn 2.1.4, Bitwuzla 0.11.1. [The log](complete/logs/verify/08-what-this-job-ran-on.log) has all 50 packages with their versions, the processor's features and what the kernel allows.

| | SHA-256 |
| --- | --- |
| `requirements.lock` | `e5740f20a5a7636432d28029be825afec7ab5b381b5d765f72900df57c763439` |
| The program Bitwuzla 0.11.1 | `050b8eaa325a867150b0f0a357aa8c18f38e6dc379862bcc9c05e1aa53cc7e33` |

## How it differs from GitHub's own run

GitHub has not run any step of PR 1. [Its check](https://github.com/windtf/invexalign/actions/runs/52492529346) is red because the job was never started: "recent account payments have failed or your spending limit needs to be increased". So [clean_run.py](../runner/clean_run.py) reads the workflow of the commit and runs every step of it as it stands. These things are different:

- The machines are containers on one computer, made from `ubuntu:24.04` with what [this](../runner/Dockerfile) and [this file](../runner/Dockerfile.plain) add. They share the kernel of that computer.
- Ubuntu's packages come over HTTPS through a proxy, and an artifact is a folder that is copied from one job to the next.
- After a step that fails, the later ones still run.
- The steps marked "added" are not in the workflow. They say what the job ran on and what the review asks for on top.

## All runs, with their failures

There were four runs. In the first two attempts something was missing in my containers that GitHub's image has, so parts of them ran again. Nothing was left out of this list.

| Run | What it was | How it ended |
| --- | --- | --- |
| [first](#first) | the workflow, the import and the 40 cases | **Three things were missing in the containers.** Without Ruby, which runs the authors' script for the TSVC loops, 19 tests were skipped and the import stopped. And the second system lacked libmpfr and libgmp, which the solver needs. The other 1,806 tests passed, and so did the 40 cases |
| [import](#import) | the import again, with Ruby | all pass |
| [first-recheck-again](#first-recheck-again) | the second job again, with the two libraries | all four proofs are accepted |
| [complete](#complete) | the whole workflow again, from a new clone | **1,825 of 1,825 tests pass, and both jobs are green** |

GitHub's image [lists Ruby 3.2.3 and GCC 13.3.0](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md), and Ubuntu's package of GCC needs both libraries.

### complete

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 11.2 | [log](complete/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 51.1 | [log](complete/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.4 | [log](complete/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 4.8 | [log](complete/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.3 | [log](complete/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 1244.3 | [log](complete/logs/verify/06-test.log) |
| `verify` | Run the demonstration | 0 | 40.9 | [log](complete/logs/verify/07-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 0.9 | [log](complete/logs/verify/08-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 9.2 | [log](complete/logs/verify/09-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.1 | [log](complete/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 18.9 | [log](complete/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.1 | [log](complete/logs/recheck/03-what-this-job-ran-on.log) |

`complete/artifacts.tar.xz`: 158,764 bytes, SHA-256 `1de586c6cfcb17e95e4c805608d23809237a71c623c303bafb2a1f6b594768e4`

`complete/tests.xml`: 215,325 bytes, SHA-256 `ff1bf634178cfffa8c7d68d008bff4ba5f8cf94ac289ded708d3db90cb921e10`

`complete/tests.json`: 247,614 bytes, SHA-256 `2d268875169b59b375a6eca13f71496f3af09c7e2d59b6c77befce891320d0f4`

`complete/summary.json`: 9,800 bytes, SHA-256 `a263de603e8ce3a6dda3a1e1e859d13944867017e44c78ede2efa143492b278d`

### import

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 23.1 | [log](import/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 66.5 | [log](import/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 299.1 | [log](import/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 3.4 | [log](import/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | R5 on the reviewed code and on this revision (added) | 0 | 17.3 | [log](import/logs/import/05-r5-on-the-reviewed-code-and-on-this-revision.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 35.7 | [log](import/logs/import/06-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | The report agrees with the records (added) | 0 | 6.7 | [log](import/logs/import/07-the-report-agrees-with-the-records.log) |
| `import` | The reference runs that are still pending (added) | 0 | 0.1 | [log](import/logs/import/08-the-reference-runs-that-are-still-pending.log) |

`import/artifacts.tar.xz`: 1,540 bytes, SHA-256 `e89b7579c674142bc269c20b89c5449fbd85ec24ccf4b6c5c9d851bbedb5539e`

`import/summary.json`: 4,491 bytes, SHA-256 `a080320c1c5c2622ce5515f924e7ab479d72ca1784383c900c9808d8b8364a62`

### first

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 14.6 | [log](first/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 36.3 | [log](first/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.2 | [log](first/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 2.6 | [log](first/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.3 | [log](first/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 1612.6 | [log](first/logs/verify/06-test.log) |
| `verify` | Run the demonstration | 0 | 66.1 | [log](first/logs/verify/07-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 0.9 | [log](first/logs/verify/08-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 9.5 | [log](first/logs/verify/09-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.2 | [log](first/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 3 | 1.2 | [log](first/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.1 | [log](first/logs/recheck/03-what-this-job-ran-on.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 13.5 | [log](first/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 36.4 | [log](first/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 2 | 157.6 | [log](first/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 3.2 | [log](first/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | R5 on the reviewed code and on this revision (added) | 0 | 13.7 | [log](first/logs/import/05-r5-on-the-reviewed-code-and-on-this-revision.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 47.3 | [log](first/logs/import/06-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | The report agrees with the records (added) | 0 | 11.1 | [log](first/logs/import/07-the-report-agrees-with-the-records.log) |
| `import` | The reference runs that are still pending (added) | 0 | 0.2 | [log](first/logs/import/08-the-reference-runs-that-are-still-pending.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 13.5 | [log](first/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 37.2 | [log](first/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 682.3 | [log](first/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.2 | [log](first/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |

`first/artifacts.tar.xz`: 502,940 bytes, SHA-256 `d7ada10df28c73ade651c27475e892c799c2b126561e8733db9941f5760f90da`

`first/tests.xml`: 219,688 bytes, SHA-256 `6fcd949fd420d63b9a6acd941ee5b037135c54b3fb1546a791394f3693e41c93`

`first/tests.json`: 248,836 bytes, SHA-256 `ee7b6289720b35382dc87ed878a703b4e6c1bbb00bcb051e98ee1263b31efa47`

`first/summary.json`: 20,636 bytes, SHA-256 `d55193cb22990abffe8e0ae12840335f786665416592bad9abaecb2c6cf1e536`

### first-recheck-again

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.1 | [log](first-recheck-again/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 25.5 | [log](first-recheck-again/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.1 | [log](first-recheck-again/logs/recheck/03-what-this-job-ran-on.log) |

`first-recheck-again/summary.json`: 8,365 bytes, SHA-256 `0f258982e9b7b504916aff3ee51cee0e601e16ba371a0085d33ce21d5887efa8`

## Do it again

    python3 runner/clean_run.py d3211a49a25304331592a128f3675e40243de129216d1ee4830948813c92b4aa \
        3c0375c129e2c1b26c59370b9be8ffba927670d3afd52e1197de93f0f39c2ae8 FOLDER --extra runner/pr1.json

It needs Docker and the two images from the files in [runner](../runner). `runner/first_version.py` made the first run, `runner/second_version.py` the runs `import` and `complete`, and `runner/third_version.py` the repeated second job. `runner/clean_run.py` is the present version. It does the same steps, and can go on after the computer restarts. Each `summary.json` names the digest of the program that made it.
