# PR 5 at `7c97046b`: the logs

Everything here is about PR 5, *Run the authors' own checker on all 59 comparisons, and pin the list of its launches*:

| | |
| --- | --- |
| Commit | `7c97046bed7c1447b70b3f9ccc5f9188cf43d299cdb64ae1541de578263f60ee` |
| Base | `3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34`, the head of PR 4 |
| Checkout | a new clone from GitHub for each job, with no changed or extra file before the first step. After the last step, `docs/benchmark.md` differs in the job `original-40`, where `make report` wrote down the times of its own run. So do the eight files of `parity/validated` in the job `records`, which made its own record of each check. They differ from the committed ones only in the commit that checked and in the time |

**The whole workflow passes on this commit.** The verifier is the one of PR 4: no file in `src/` differs. New are the last 15 runs of the authors' own checker, and a pinned list of all 76 launches of it.

| What was asked for | What came out | Log |
| --- | --- | --- |
| Setup, Appendix A, fixtures, lint | all end with status 0 | [final](#final) |
| All tests | 6,019 ran, 6,019 passed, none was skipped. 4,142 seconds | [log](final/logs/verify/06-test.log), [each test with its time](final/tests.json), [JUnit](final/tests.xml), [the names that pytest collects](final/logs/verify/10-the-names-of-all-tests.log) |
| Each extra package in an environment of its own | status 0 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| The demonstration of the tool | status 0 | [log](final/logs/verify/08-run-the-demonstration.log) |
| The new and the committed bit-flip proofs, checked on a second system that has only Python and the solver | all four are accepted: 119, 89, 101 and 77 obligations hold | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| Every launch of the authors' checker, judged again from its sealed record, and held against the ledger and the pinned list | 76 launches, 59 of the 59 comparisons attempted, none pending | [log](final/logs/import/06-every-launch-of-the-authors-checker-judged-again-from-its-se.log) |
| All 202 published runs of this tool, judged afresh | all hold, as in PR 4 | [log](final/logs/records/06-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| The project's own 40 cases | compared name by name, 40 of 40 give the outcome that they gave before this work | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |
| The import made again, P01 to P06, and the 59 comparisons with the tool as it was before | no difference | [import](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |

## What the new tests show

They stand in [`tests/test_parity_checker.py`](https://github.com/windtf/invexalign/blob/7c97046bed7c1447b70b3f9ccc5f9188cf43d299cdb64ae1541de578263f60ee/tests/test_parity_checker.py). Each works on a copy of the ledger, the list and the records.

| Test | What it does | What has to happen |
| --- | --- | --- |
| `test_every_comparison_has_a_measured_run` | reads the ledger | each of the 59 has one main run that ended by itself or at one of its two limits, and the three examples are the ones that are proved |
| `test_a_launch_that_was_cut_off_does_not_stand_in_for_a_run`, for four comparisons | leaves only the launch that a stop of the machine cut off | the comparison is pending again |
| `test_every_launch_of_this_repository_is_published` | compares the list, the ledger and the packed files | the same 76 launches in each |
| `test_a_launch_that_was_published_cannot_go`, for three launches | takes a launch out, and writes a ledger that fits what is left | `check`, `collect`, `publish`, `run --pending` and the report stop and name it |
| `test_a_launch_that_was_published_cannot_change` | puts in another record, sealed anew, with a ledger that fits it | the commands stop and name what differs |
| `test_the_rules_cannot_change_how_a_published_launch_ended` | has the rules give another outcome | the same |
| `test_the_inventory_itself_has_a_pin` | takes a launch out of the list, too, and then the whole list | its digest in `parity/frozen.json` does not fit |
| `test_a_launch_that_turns_up_later_does_not_come_before_a_published_one` | puts in a run with an earlier time, which would count as the first | the published one still counts, and nobody can publish the new one |
| `test_a_new_launch_is_added_and_nothing_else_changes` | puts in a later run | the control: it is added, and all others stay as they are |
| `test_the_ledger_has_to_be_right_before_anything_is_published` | publishes with a ledger that does not know the new run | it is refused |

## Where it ran

Ubuntu 24.04.5 LTS in new containers, on Linux 6.18.44 with an Intel Xeon at 2.10 GHz, four cores, and 16 GB of memory. Python 3.12.3, clang, lld and llvm 18.1.3, GCC 13.3.0, qemu-user 8.2.2, Unicorn 2.1.4, Bitwuzla 0.11.1. Processes can be watched (`ptrace`), and the debug registers work. [The log](final/logs/verify/09-what-this-job-ran-on.log) has all packages with their versions, the processor's features and what the kernel allows.

| | SHA-256 |
| --- | --- |
| `requirements.lock` | `17a5221b2fed21b9fe51f08b3d2ee7c31d86a5f6fc4bf0c5de025f84fa08d814` |
| The program Bitwuzla 0.11.1 | `050b8eaa325a867150b0f0a357aa8c18f38e6dc379862bcc9c05e1aa53cc7e33` |

The job `verify` came first. Beside it the machine did only work with the lowest priority, which gets a core when nothing else wants it. The job `recheck` came next, and then the other three ran next to each other, together with tests of the next pull request that had a lower priority. [lanes.sh](runner/lanes.sh) did that.

The runs of the authors' checker themselves are not part of this. They took 27.7 hours, in a container of their own with the authors' image, one core for each. `parity/attempts` has the sealed record of each, and `parity/checker/` says how to start one.

## How it differs from GitHub's own run

GitHub has not run any step of PR 5, because it refuses to start jobs until the account's billing is settled. So [clean_run.py](runner/clean_run.py) reads the workflow of the commit and runs every step of it as it stands. The differences are the ones that [PR 2's page](https://github.com/windtf/invexalign/blob/3b7094cf985a026558ea5f5943a707fc1e42eec58f3837af9b8bfbdfd9cef369/pr2/README.md#how-it-differs-from-githubs-own-run) lists.

## final

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 15.9 | [log](final/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 28.6 | [log](final/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.1 | [log](final/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 4.5 | [log](final/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.2 | [log](final/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 4141.5 | [log](final/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 0 | 94.0 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 0 | 53.1 | [log](final/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 2.0 | [log](final/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 13.2 | [log](final/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.2 | [log](final/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 18.3 | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.3 | [log](final/logs/recheck/03-what-this-job-ran-on.log) |
| `records` | Install the compiler and the AArch64 emulator (added) | 0 | 17.6 | [log](final/logs/records/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `records` | Install the pinned packages and Bitwuzla (added) | 0 | 52.7 | [log](final/logs/records/02-install-the-pinned-packages-and-bitwuzla.log) |
| `records` | The files that the second and the third review pin, against their digests (added) | 0 | 0.3 | [log](final/logs/records/03-the-files-that-the-second-and-the-third-review-pin-against-t.log) |
| `records` | The report agrees with the records (added) | 0 | 1205.3 | [log](final/logs/records/04-the-report-agrees-with-the-records.log) |
| `records` | Get the packed files from the other branches, each by its commit and its digest (added) | 0 | 2.5 | [log](final/logs/records/05-get-the-packed-files-from-the-other-branches-each-by-its-com.log) |
| `records` | Every published run, unpacked, judged afresh, and held against the record of the last check (added) | 0 | 886.0 | [log](final/logs/records/06-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| `records` | The commands of the review for R12, on the series m4 in this clone (added) | 0 | 653.4 | [log](final/logs/records/07-the-commands-of-the-review-for-r12-on-the-series-m4-in-this-.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 12.0 | [log](final/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 42.7 | [log](final/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 2797.9 | [log](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.3 | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 18.3 | [log](final/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 50.9 | [log](final/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 1640.9 | [log](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 5.7 | [log](final/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 46.0 | [log](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | Every launch of the authors' checker, judged again from its sealed record, and held against the ledger and the pinned list (added) | 0 | 9.4 | [log](final/logs/import/06-every-launch-of-the-authors-checker-judged-again-from-its-se.log) |
| `import` | How many of the 59 runs of the authors' checker are here, and what is pending (added) | 0 | 0.3 | [log](final/logs/import/07-how-many-of-the-59-runs-of-the-authors-checker-are-here-and-.log) |

`final/artifacts.tar.xz`: 993,168 bytes, SHA-256 `3b04f4e371f9c617d904d615fc9f233c84eba93e0612753e3babbe87c8cf75af`

`final/tests.xml`: 4,588,079 bytes, SHA-256 `4f3c1b34b958cfd895b19cc2c5b2a5aa553f694f4739448ac5e676d1c03e8fe4`

`final/tests.json`: 856,116 bytes, SHA-256 `c26da48e64bd2ec4dcb11ef936af1c884315d203e00d8fe50cedc1e317008aeb`

`final/summary.json`: 21,413 bytes, SHA-256 `d8aa329a9eea1472bdd530dfdc6ef17757289817cfe4fbd4ca0eeb6f8537da8f`

## Do it again

    runner/quiet.sh pr5 7c97046bed7c1447b70b3f9ccc5f9188cf43d299cdb64ae1541de578263f60ee \
        3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34 \
        pr5.json verify recheck records original-40 import

It needs Docker and the two images from the files in [runner](runner), as for [PR 2](https://github.com/windtf/invexalign/blob/3b7094cf985a026558ea5f5943a707fc1e42eec58f3837af9b8bfbdfd9cef369/pr2/README.md#do-it-again). [pr5.json](runner/pr5.json) has the jobs beside the workflow. The records and logs come into a folder `clean/pr5` beside `runner`.
