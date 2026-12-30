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

### first

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 13.0 | [log](first/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 35.1 | [log](first/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.2 | [log](first/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 3.8 | [log](first/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.3 | [log](first/logs/verify/05-lint.log) |
| `verify` | Test | 2 | 1170.5 | [log](first/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 2 | 32.6 | [log](first/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 2 | 2.7 | [log](first/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 0.8 | [log](first/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 9.7 | [log](first/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.2 | [log](first/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 3 | 1.1 | [log](first/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.1 | [log](first/logs/recheck/03-what-this-job-ran-on.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 15.7 | [log](first/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 34.6 | [log](first/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 220.7 | [log](first/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 2.8 | [log](first/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 47.5 | [log](first/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | The report agrees with the records (added) | 0 | 7.3 | [log](first/logs/import/06-the-report-agrees-with-the-records.log) |
| `import` | The reference runs that are still pending (added) | 0 | 0.1 | [log](first/logs/import/07-the-reference-runs-that-are-still-pending.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 16.4 | [log](first/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 35.7 | [log](first/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 2 | 1095.7 | [log](first/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 1 | 0.1 | [log](first/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |

`first/tests.xml`: 1,694,523 bytes, SHA-256 `380039405d97f8cdeab46eb18574b62756cce2d11dca5224e940f80f6321b476`

`first/tests.json`: 481,230 bytes, SHA-256 `f9ce1e2cdd20ae90f4251c6da60677c007e070d562e6f21d83ac9ba68211ec55`

`first/summary.json`: 101,806 bytes, SHA-256 `abcc7424c1f6d17389464261670e175ca842e62fb6d96c74131301ca527940b4`

### second

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 13.2 | [log](second/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 32.1 | [log](second/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.2 | [log](second/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 3.4 | [log](second/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.3 | [log](second/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 2075.0 | [log](second/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 0 | 83.4 | [log](second/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 0 | 43.8 | [log](second/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 0.8 | [log](second/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 9.0 | [log](second/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.1 | [log](second/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 18.0 | [log](second/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.1 | [log](second/logs/recheck/03-what-this-job-ran-on.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 10.5 | [log](second/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 32.3 | [log](second/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 200.0 | [log](second/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 3.9 | [log](second/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 46.8 | [log](second/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | The report agrees with the records (added) | 0 | 8.0 | [log](second/logs/import/06-the-report-agrees-with-the-records.log) |
| `import` | The reference runs that are still pending (added) | 0 | 0.1 | [log](second/logs/import/07-the-reference-runs-that-are-still-pending.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 15.7 | [log](second/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 32.3 | [log](second/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 1408.1 | [log](second/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.1 | [log](second/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |

`second/tests.xml`: 763,914 bytes, SHA-256 `435e24c66781208d6871eedc2b59f2cf442ff6aa3ec0fb7b784695d677b16094`

`second/tests.json`: 450,465 bytes, SHA-256 `8c4d973244689c18987ae974a56b01d224341fa1dcd9399e348fe06842487588`

`second/summary.json`: 16,022 bytes, SHA-256 `6b116ecd3aa858b04eef788da992498dbc4b2547571bdd79b0e122d0e98e7447`

### interrupted

| Job | Log | SHA-256 |
| --- | --- | --- |
| `import` | [01-install-the-compiler-and-the-aarch64-emulator](interrupted/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) | `50a77fe6bc390e2999450a02a002b3953269f15193416c18f01920ab90c211cd` |
| `import` | [02-install-the-pinned-packages-and-bitwuzla](interrupted/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) | `2f5ee3502412614eb65ae290dbb2fa64eafab5217a37014a5c69a3c9568befab` |
| `import` | [03-make-the-import-again-build-the-programs-again-with-the-old-](interrupted/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) | `9fcf0c49001f3948e01cbb9b70a2dad8ab0b2c9f54ec1e4d01cdc67b78057e09` |
| `import` | [04-p01-to-p06-test-by-test](interrupted/logs/import/04-p01-to-p06-test-by-test.log) | `02488727d570a7279efa826da45457854a62f8018645cc95cf020cae760a960f` |
| `import` | [05-the-59-comparisons-with-the-tool-as-it-was-before-this-work](interrupted/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) | `fda3f0b47c2313d33d6fc09888d6536d49f635df55a2064b576ab01a2b031411` |
| `import` | [06-the-report-agrees-with-the-records](interrupted/logs/import/06-the-report-agrees-with-the-records.log) | `352eeef4ecf375739a5abf4edadc72c3dd20147250d7226307c5bf035f3a4208` |
| `import` | [07-the-reference-runs-that-are-still-pending](interrupted/logs/import/07-the-reference-runs-that-are-still-pending.log) | `ea7e52839559e9b74e06252371067febcf459968328d9cd1167ae29b50c36c1f` |
| `original-40` | [01-install-the-compiler-and-the-aarch64-emulator](interrupted/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) | `7bbafbe0c08b0bcd892eed618ee845f243c4989cd6edd03d7cbda9c245203e18` |
| `original-40` | [02-install-the-pinned-packages-and-bitwuzla](interrupted/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) | `327bf6c9a9be33435cec7b9fed922a111ff839e7e954152b131af0beef4be00e` |
| `original-40` | [03-run-the-project-s-own-40-cases](interrupted/logs/original-40/03-run-the-project-s-own-40-cases.log) | `3a907d5d26daa8fea5c3cbea14856e7f63710139226076478f1989d5e9997ff7` |
| `verify` | [01-install-the-compiler-and-the-aarch64-emulator](interrupted/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) | `03dc5b8d7224c4382db432bd809b3736343e252df42d21e2f65d56590d2e3a5d` |
| `verify` | [02-install-the-pinned-packages-and-bitwuzla](interrupted/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) | `327bf6c9a9be33435cec7b9fed922a111ff839e7e954152b131af0beef4be00e` |
| `verify` | [03-run-both-cases-of-appendix-a](interrupted/logs/verify/03-run-both-cases-of-appendix-a.log) | `d277f4b4923c543de72ce44641daad435026850c809bc736b547228118bde2e5` |
| `verify` | [04-rebuild-the-fixtures-and-compare](interrupted/logs/verify/04-rebuild-the-fixtures-and-compare.log) | `304c5e23bbf7a427d902f0c9326767e93b0f12009d9c9aca1b3480f441da76bc` |
| `verify` | [05-lint](interrupted/logs/verify/05-lint.log) | `83954788facdceabf268d721ae970fa71e027d81d1b1291796ce2814f17566f9` |
| `verify` | [06-test](interrupted/logs/verify/06-test.log) | `a58084e092a617bb9d0948428a3628a4e7d18b7bad13abd55ce33d7b854a8114` |

### no-network

| Job | Log | SHA-256 |
| --- | --- | --- |
| `import` | [01-install-the-compiler-and-the-aarch64-emulator](no-network/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) | `46a7895fefa647ff0794d4733cf2a082c51b8b7f5fab7bf89b750e0398e06222` |
| `import` | [02-install-the-pinned-packages-and-bitwuzla](no-network/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) | `2f5ee3502412614eb65ae290dbb2fa64eafab5217a37014a5c69a3c9568befab` |
| `import` | [03-make-the-import-again-build-the-programs-again-with-the-old-](no-network/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) | `2af2606434c8d887cd455bcc16cd69ee6a4ad9b05d2fcbe696c67fbbc61ac1e5` |
| `original-40` | [01-install-the-compiler-and-the-aarch64-emulator](no-network/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) | `f9e8594e23061bdb982ae5a37139b8f441ce5bc858cfaf473e54a7bf3233a316` |
| `original-40` | [02-install-the-pinned-packages-and-bitwuzla](no-network/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) | `327bf6c9a9be33435cec7b9fed922a111ff839e7e954152b131af0beef4be00e` |
| `original-40` | [03-run-the-project-s-own-40-cases](no-network/logs/original-40/03-run-the-project-s-own-40-cases.log) | `6add2109d17651190444c4b2ffbbc8543f805983af8963a68cf472617fbbcb68` |
| `verify` | [01-install-the-compiler-and-the-aarch64-emulator](no-network/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) | `6d582354d67b75e86a51e5a3bed243d14bf8c4a7ce0eb23fd66e5d332aab61ab` |
| `verify` | [02-install-the-pinned-packages-and-bitwuzla](no-network/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) | `327bf6c9a9be33435cec7b9fed922a111ff839e7e954152b131af0beef4be00e` |
| `verify` | [03-run-both-cases-of-appendix-a](no-network/logs/verify/03-run-both-cases-of-appendix-a.log) | `d277f4b4923c543de72ce44641daad435026850c809bc736b547228118bde2e5` |
| `verify` | [04-rebuild-the-fixtures-and-compare](no-network/logs/verify/04-rebuild-the-fixtures-and-compare.log) | `8a401043d779c9f18a9dcc6299ee9d24322a554d563e06452d61cd9b99dbe822` |
| `verify` | [05-lint](no-network/logs/verify/05-lint.log) | `83954788facdceabf268d721ae970fa71e027d81d1b1291796ce2814f17566f9` |
| `verify` | [06-test](no-network/logs/verify/06-test.log) | `5e6d9ed08650ab765d41fbb7239c23a8e72e9adcdd4a088547191d18eb4c9dc0` |

### one-failed

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 15.9 | [log](one-failed/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 34.0 | [log](one-failed/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.2 | [log](one-failed/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 4.1 | [log](one-failed/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.4 | [log](one-failed/logs/verify/05-lint.log) |
| `verify` | Test | 2 | 1889.1 | [log](one-failed/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 0 | 89.5 | [log](one-failed/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 0 | 42.9 | [log](one-failed/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 1.1 | [log](one-failed/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 9.5 | [log](one-failed/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 1.3 | [log](one-failed/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 21.9 | [log](one-failed/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.3 | [log](one-failed/logs/recheck/03-what-this-job-ran-on.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 16.8 | [log](one-failed/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 40.1 | [log](one-failed/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 207.1 | [log](one-failed/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 3.1 | [log](one-failed/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 47.1 | [log](one-failed/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | The report agrees with the records (added) | 0 | 7.0 | [log](one-failed/logs/import/06-the-report-agrees-with-the-records.log) |
| `import` | The reference runs that are still pending (added) | 0 | 0.2 | [log](one-failed/logs/import/07-the-reference-runs-that-are-still-pending.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 17.5 | [log](one-failed/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 34.2 | [log](one-failed/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 1316.9 | [log](one-failed/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.2 | [log](one-failed/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |

`one-failed/tests.xml`: 764,485 bytes, SHA-256 `fe5ce5c0f52d034fede07506da653bebf511fddb9213654caa5c0d8074bca76e`

`one-failed/tests.json`: 450,671 bytes, SHA-256 `077ef2316db2a3b4a90014faa17cebc6758662fe35c4b5ef739b2d3d16be58f1`

`one-failed/summary.json`: 16,648 bytes, SHA-256 `db38d78dcbcf523e2a5b1fc76f195f16cd0df90be4dbf13a8d87d57a80fc2de5`

### failed-test

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `failed-test` | Install the compiler and the AArch64 emulator (added) | 0 | 15.1 | [log](failed-test/logs/failed-test/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `failed-test` | Install the pinned packages and Bitwuzla (added) | 0 | 32.1 | [log](failed-test/logs/failed-test/02-install-the-pinned-packages-and-bitwuzla.log) |
| `failed-test` | The test that ran out of time, alone, five times (added) | 0 | 15.2 | [log](failed-test/logs/failed-test/03-the-test-that-ran-out-of-time-alone-five-times.log) |

`failed-test/summary.json`: 2,320 bytes, SHA-256 `e170aeac8465d6c00cecb9efe66ae029aefbe53bfb400cc98782f939fd3578b4`

### final

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 15.7 | [log](final/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 33.3 | [log](final/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.1 | [log](final/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 3.1 | [log](final/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.2 | [log](final/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 1379.4 | [log](final/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 0 | 85.8 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 0 | 43.3 | [log](final/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 1.0 | [log](final/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 8.8 | [log](final/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.2 | [log](final/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 17.5 | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.1 | [log](final/logs/recheck/03-what-this-job-ran-on.log) |
| `review` | Install the compiler and the AArch64 emulator (added) | 0 | 16.8 | [log](final/logs/review/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `review` | Install the pinned packages and Bitwuzla (added) | 0 | 34.5 | [log](final/logs/review/02-install-the-pinned-packages-and-bitwuzla.log) |
| `review` | Every finding on the code that had the fault and on this revision (added) | 0 | 658.6 | [log](final/logs/review/03-every-finding-on-the-code-that-had-the-fault-and-on-this-rev.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 13.7 | [log](final/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 29.5 | [log](final/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 167.0 | [log](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 2.6 | [log](final/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 26.1 | [log](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | The report agrees with the records (added) | 0 | 6.0 | [log](final/logs/import/06-the-report-agrees-with-the-records.log) |
| `import` | The reference runs that are still pending (added) | 0 | 0.1 | [log](final/logs/import/07-the-reference-runs-that-are-still-pending.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 9.8 | [log](final/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 30.3 | [log](final/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 794.2 | [log](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.1 | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |

`final/artifacts.tar.xz`: 761,288 bytes, SHA-256 `4fe7bcdee08525d2a3589698eed2a8b01ac15b6857bccaf3b1b433b34a479069`

`final/tests.xml`: 763,950 bytes, SHA-256 `9daa540e658b66a2fcded0c6964dff4c8fce373773f71231f7b1206120e7eb9d`

`final/tests.json`: 450,440 bytes, SHA-256 `894ccf7e5e3d057ee7756286ed9671b33df99551ae5fdcfbbb9805c8f55c9162`

`final/summary.json`: 18,361 bytes, SHA-256 `6db4afecb48af86e3b7594d2b5795d0de2d8b9651e2efbfab76b7a497cfb4a1a`

## Do it again

    runner/quiet.sh 15078a081df42a4841ec1b334b2ec5ac5a62b245f91c2490aa5c47d0dbb4cf42 \
        d3211a49a25304331592a128f3675e40243de129216d1ee4830948813c92b4aa \
        FOLDER runner/pr2.json verify,recheck review import original-40

It needs Docker and the two images from the files in [runner](../runner). [quiet.sh](../runner/quiet.sh) starts [clean_run.py](../runner/clean_run.py) for one group of jobs after another. [pr2.json](../runner/pr2.json) has the jobs beside the workflow. `runner/third_version.py` made the runs `first` and `second`, and `runner/fourth_version.py` the later ones. `runner/clean_run.py` is the present version. Each `summary.json` names the digest of the program that made it. The two runs that were cut off have no summary.
