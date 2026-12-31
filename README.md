# PR 5 at `e0bf1912`: the evidence

Everything here is about PR 5, *Run the authors' own checker on all 59 comparisons, and pin the list of its launches*:

| | |
| --- | --- |
| Commit | [`e0bf1912f2059a83971deb7df9d860e94017d0f0da36786723a07e1b9154f7c6`](https://github.com/windtf/InvVexAlign/commit/e0bf1912f2059a83971deb7df9d860e94017d0f0da36786723a07e1b9154f7c6) |
| Base | `3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34`, the last commit of PR 4. `main` has the same files |
| Checkout | a new clone from GitHub for each job, with no changed or extra file before the first step. After the last step, `docs/benchmark.md` differs in the job `original-40`, where `make report` wrote down the times of its own run. So do the eight files of `parity/validated` in the job `records`, which made its own record of each check. They differ from the committed ones only in the commit that checked and in the time |

**Everything that the review of `7c97046b` asks for passes on this commit, and so does the whole workflow.** The verifier is the one of PR 4: no file in `src/` differs.

## The review of `7c97046b`

The review found that two archives could claim one launch of the authors' checker, and that each table then counted another one of the two. This page has what the review asks for.

| | |
| --- | --- |
| Fixed commit | [`e0bf1912f2059a83971deb7df9d860e94017d0f0da36786723a07e1b9154f7c6`](https://github.com/windtf/InvVexAlign/commit/e0bf1912f2059a83971deb7df9d860e94017d0f0da36786723a07e1b9154f7c6) |
| The repair | [`d4259b942f47d713d2292bfd08053a30310ca88cb4ac5740d23468912dc1762b`](https://github.com/windtf/InvVexAlign/commit/d4259b942f47d713d2292bfd08053a30310ca88cb4ac5740d23468912dc1762b). Two commits follow. The first writes the finding down. The second makes a few sentences exact, and adds five of the new tests to the list of conditions. Neither changes what the code does |
| Reviewed commit | [`7c97046bed7c1447b70b3f9ccc5f9188cf43d299cdb64ae1541de578263f60ee`](https://github.com/windtf/InvVexAlign/commit/7c97046bed7c1447b70b3f9ccc5f9188cf43d299cdb64ae1541de578263f60ee) |
| Where it ran | a new Ubuntu 24.04 container with a new clone from GitHub, after `make setup`. The runs of our own tool came with `make parity-fetch` |

**On the reviewed commit, 96 of the 97 tests fail, and the valid retry passes. On the fixed commit all 97 pass. All four commands end with status 0.**

| What the review asks for | What came out | Log |
| --- | --- | --- |
| The block with the tests, unchanged | 93 lines, SHA-256 `48e9c71052fb921fa96b4d762a06817159a8961d7c7a1d01d784fece204a894c` | [check](review/logs/attempt-ids/03-the-tests-of-the-review-are-in-the-file-byte-for-byte-as-the.log), [the block](review/tests-of-the-review.txt) |
| Before: `python -m pytest -vv tests/test_parity_checker.py -k archive_identity` on `7c97046b` | 96 failed, 1 passed. Exit status 1 | [log](review/logs/attempt-ids/04-before-the-97-tests-of-the-review-on-7c97046b-in-a-checkout-.log), [JUnit](review/before.xml) |
| After: the same command on `e0bf1912` | 97 passed. Exit status 0 | [log](review/logs/attempt-ids/05-after-the-same-97-tests-on-this-commit.log), [JUnit](review/after.xml) |
| `python -m pytest -q tests/test_parity_checker.py tests/test_parity_report.py` | 224 tests, and all pass. The log has a dot for each, because the project's settings add a second `-q`. Exit status 0 | [log](review/logs/attempt-ids/07-1-python-m-pytest-q-tests-test-parity-checker-py-tests-test-.log) |
| `python parity/checker.py check` | `checker: main series, 59 of 59 attempted, 0 pending`. Exit status 0 | [log](review/logs/attempt-ids/08-2-python-parity-checker-py-check.log) |
| `python parity/report.py --check` | `report: up to date`. Exit status 0 | [log](review/logs/attempt-ids/09-3-python-parity-report-py-check.log) |
| `git diff --exit-code 7c97046b… HEAD -- parity/attempts parity/frozen.json parity/report.json docs/parity.md` | no difference. Exit status 0 | [log](review/logs/attempt-ids/10-4-git-diff-exit-code-from-the-reviewed-commit-to-this-one-fo.log) |
| 76 different launch IDs, 59 counted comparisons, nothing pending, three proofs, and the other 56 outcomes as reviewed | 76 archives, 76 different launches inside. 59 counted, 0 pending, proved: aplas17, paper_example, strlen. The other 56 are as in the reviewed commit: 34 crashed, 4 out of memory, 18 timed out. | [log](review/logs/attempt-ids/11-76-different-launches-59-results-nothing-pending-three-proof.log) |
| A row for each test and each parameter: what the old code did, what this code does, and the decision | 131 rows: 131 PASS. 128 of the tests fail on the old code, and 3 are controls | [IDENTITY.json](review/IDENTITY.json), [log](review/logs/attempt-ids/12-the-finding-on-both-commits-the-97-tests-and-the-34-about-it.log) |

The authors' checker did not run again. All 76 archives, the ledger, the published list and the page with the results are the ones that were reviewed, byte for byte.

### How the 96 fail on the reviewed commit

| What the old code does with the bad archives | Tests |
| --- | ---: |
| It works through the whole set to the end | 41 |
| It starts a launch, or judges the runs of our own tool | 28 |
| It writes into the folder with the evidence | 8 |
| It stops, but for another reason, such as a ledger that does not fit | 19 |

### What the repair does

`checker.ledger()` opens every archive and reads the `attempt` in its `request.json`. If two files have the same one, it stops with `duplicate attempt ID`, the ID and all files that claim it. Then each file has to be called exactly `<attempt>.tar.xz`, or it stops with `archive filename mismatch`. Only then does it judge the records, compare them with the published list, count, or work out what is pending. It uses the bytes that it has just checked, and reads no file twice. `collect`, `check`, `publish`, `run` and the report all start there. The two other commands, `prepare` and `lost`, use no archive.

The fault had neighbours that the 97 tests do not reach. They are closed, too, and 34 more tests show it:

- An archive that names no launch, or two, stops everything. So does one that is cut off.
- A file that ends with `.TAR.XZ` was passed over. Now it is an archive with a wrong name.
- `collect` wrote the archives of new launches first and looked afterwards. Now it looks first.
- `checker.py run CASE` did not look at the archives at all.
- If the old ledger had two rows for one launch, `collect` compared only the last one.
- `published.json`, `ledger.json` and `frozen.json` could say something twice, and the last word won.

One of these tests makes 250 random sets of up to five archives, and holds the answer against a second opinion about which sets are sound.

The records of our own tool do not have this gap. A packed file is found by the name of its attempt and by its digest, and what it holds has to be of that attempt. A second row, a second start or a second entry is refused already.

## The complete workflow

| What was asked for | What came out | Log |
| --- | --- | --- |
| Setup, Appendix A, fixtures, lint | all end with status 0 | [final](#final) |
| All tests | 6,153 ran, 6,153 passed, none was skipped. 4,118 seconds | [log](final/logs/verify/06-test.log), [each test with its time](final/tests.json), [JUnit](final/tests.xml), [the names that pytest collects](final/logs/verify/10-the-names-of-all-tests.log) |
| Each extra package in an environment of its own | status 0 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| The demonstration of the tool | status 0 | [log](final/logs/verify/08-run-the-demonstration.log) |
| The new and the committed bit-flip proofs, checked on a second system that has only Python and the solver | all four are accepted: 119, 89, 101 and 77 obligations hold | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| Every launch of the authors' checker, judged again from its sealed record, and held against the ledger and the pinned list | 76 launches, 59 of the 59 comparisons attempted, none pending | [log](final/logs/import/06-every-launch-of-the-authors-checker-judged-again-from-its-se.log) |
| All 202 published runs of this tool, judged afresh | all hold, as in PR 4 | [log](final/logs/records/06-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| The project's own 40 cases | compared name by name, 40 of 40 give the outcome that they gave before this work | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |
| The import made again, P01 to P06, and the 59 comparisons with the tool as it was before | no difference | [import](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |

## What the other tests of this pull request show

They stand beside the ones of the review in [`tests/test_parity_checker.py`](https://github.com/windtf/invexalign/blob/e0bf1912f2059a83971deb7df9d860e94017d0f0da36786723a07e1b9154f7c6/tests/test_parity_checker.py), and `7c97046b` had them already. Each works on a copy of the ledger, the list and the records.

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

## final

| Job | Step | Exit status | Seconds | Log |
| --- | --- | --- | --- | --- |
| `verify` | Install the compiler and the AArch64 emulator | 0 | 16.3 | [log](final/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 30.7 | [log](final/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.2 | [log](final/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 4.4 | [log](final/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.3 | [log](final/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 4117.7 | [log](final/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 0 | 130.8 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 0 | 58.1 | [log](final/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 1.1 | [log](final/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 13.2 | [log](final/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.3 | [log](final/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 30.2 | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.2 | [log](final/logs/recheck/03-what-this-job-ran-on.log) |
| `attempt-ids` | Install the compiler and the AArch64 emulator (added) | 0 | 14.4 | [log](final/logs/attempt-ids/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `attempt-ids` | Install the pinned packages and Bitwuzla (added) | 0 | 30.9 | [log](final/logs/attempt-ids/02-install-the-pinned-packages-and-bitwuzla.log) |
| `attempt-ids` | The tests of the review are in the file byte for byte as they came (added) | 0 | 0.1 | [log](final/logs/attempt-ids/03-the-tests-of-the-review-are-in-the-file-byte-for-byte-as-the.log) |
| `attempt-ids` | Before: the 97 tests of the review on 7c97046b, in a checkout of its own. 96 have to fail, and the valid retry has to pass (added) | 0 | 33.2 | [log](final/logs/attempt-ids/04-before-the-97-tests-of-the-review-on-7c97046b-in-a-checkout-.log) |
| `attempt-ids` | After: the same 97 tests on this commit (added) | 0 | 22.6 | [log](final/logs/attempt-ids/05-after-the-same-97-tests-on-this-commit.log) |
| `attempt-ids` | Get the saved runs of our own tool, which the report needs (added) | 0 | 1.7 | [log](final/logs/attempt-ids/06-get-the-saved-runs-of-our-own-tool-which-the-report-needs.log) |
| `attempt-ids` | 1. python -m pytest -q tests/test_parity_checker.py tests/test_parity_report.py (added) | 0 | 927.6 | [log](final/logs/attempt-ids/07-1-python-m-pytest-q-tests-test-parity-checker-py-tests-test-.log) |
| `attempt-ids` | 2. python parity/checker.py check (added) | 0 | 7.4 | [log](final/logs/attempt-ids/08-2-python-parity-checker-py-check.log) |
| `attempt-ids` | 3. python parity/report.py --check (added) | 0 | 840.2 | [log](final/logs/attempt-ids/09-3-python-parity-report-py-check.log) |
| `attempt-ids` | 4. git diff --exit-code, from the reviewed commit to this one, for the files with the evidence (added) | 0 | 0.1 | [log](final/logs/attempt-ids/10-4-git-diff-exit-code-from-the-reviewed-commit-to-this-one-fo.log) |
| `attempt-ids` | 76 different launches, 59 results, nothing pending, three proofs, and the other 56 results as in the reviewed commit (added) | 0 | 9.6 | [log](final/logs/attempt-ids/11-76-different-launches-59-results-nothing-pending-three-proof.log) |
| `attempt-ids` | The finding on both commits: the 97 tests and the 34 about its neighbours, with a row for each test and each parameter (added) | 0 | 43.8 | [log](final/logs/attempt-ids/12-the-finding-on-both-commits-the-97-tests-and-the-34-about-it.log) |
| `attempt-ids` | Nothing in the checkout has changed (added) | 0 | 0.7 | [log](final/logs/attempt-ids/13-nothing-in-the-checkout-has-changed.log) |
| `records` | Install the compiler and the AArch64 emulator (added) | 0 | 16.7 | [log](final/logs/records/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `records` | Install the pinned packages and Bitwuzla (added) | 0 | 35.1 | [log](final/logs/records/02-install-the-pinned-packages-and-bitwuzla.log) |
| `records` | The files that the second and the third review pin, against their digests (added) | 0 | 0.2 | [log](final/logs/records/03-the-files-that-the-second-and-the-third-review-pin-against-t.log) |
| `records` | The report agrees with the records (added) | 0 | 592.2 | [log](final/logs/records/04-the-report-agrees-with-the-records.log) |
| `records` | Get the packed files from the other branches, each by its commit and its digest (added) | 0 | 1.4 | [log](final/logs/records/05-get-the-packed-files-from-the-other-branches-each-by-its-com.log) |
| `records` | Every published run, unpacked, judged afresh, and held against the record of the last check (added) | 0 | 693.5 | [log](final/logs/records/06-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| `records` | The commands of the review for R12, on the series m4 in this clone (added) | 0 | 705.0 | [log](final/logs/records/07-the-commands-of-the-review-for-r12-on-the-series-m4-in-this-.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 17.3 | [log](final/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 35.4 | [log](final/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 2328.7 | [log](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.1 | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 12.3 | [log](final/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 41.5 | [log](final/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 1315.7 | [log](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 3.1 | [log](final/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 30.9 | [log](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | Every launch of the authors' checker, judged again from its sealed record, and held against the ledger and the pinned list (added) | 0 | 8.1 | [log](final/logs/import/06-every-launch-of-the-authors-checker-judged-again-from-its-se.log) |
| `import` | How many of the 59 runs of the authors' checker are here, and what is pending (added) | 0 | 0.2 | [log](final/logs/import/07-how-many-of-the-59-runs-of-the-authors-checker-are-here-and-.log) |

`final/artifacts.tar.xz`: 1,094,024 bytes, SHA-256 `2ff15928d7325dff39830e81942c237bde8c8d022737a0dc2869ef0875bd196a`

`final/tests.xml`: 4,605,094 bytes, SHA-256 `9657daaa6a21aca03bcd3e801df61cb7db921b47e7fe21ec1f43374fe75871e1`

`final/tests.json`: 875,466 bytes, SHA-256 `419317c2b9b1fa95b243d1a26221475953770674fa23d8d67768eda0f219ac60`

`final/summary.json`: 31,968 bytes, SHA-256 `da58379dca63f1ebe146fb70c569e0e0d617e9f9dde67024f06889339c666110`

## Where it ran

Ubuntu 24.04.5 LTS in new containers, on Linux 6.18.44 with an Intel Xeon at 2.10 GHz, four cores, and 16 GB of memory. Python 3.12.3, clang, lld and llvm 18.1.3, GCC 13.3.0, qemu-user 8.2.2, Unicorn 2.1.4, Bitwuzla 0.11.1. Processes can be watched (`ptrace`), and the debug registers work. [The log](final/logs/verify/09-what-this-job-ran-on.log) has all packages with their versions, the processor's features and what the kernel allows.

| | SHA-256 |
| --- | --- |
| `requirements.lock` | `17a5221b2fed21b9fe51f08b3d2ee7c31d86a5f6fc4bf0c5de025f84fa08d814` |
| The program Bitwuzla 0.11.1 | `050b8eaa325a867150b0f0a357aa8c18f38e6dc379862bcc9c05e1aa53cc7e33` |

The job `attempt-ids` with the checks of the review came first, beside tests of a later pull request that had a lower priority. Then `verify` had the machine to itself, up to work with the lowest priority, which gets a core when nothing else wants it. The job `recheck` came next, and then the other three ran next to each other, beside a few tests of a later pull request that had a small share of the machine. [quiet.sh](runner/quiet.sh) keeps this order.

The runs of the authors' checker themselves are not part of this. They took 27.7 hours, in a container of their own with the authors' image, one core for each. `parity/attempts` has the sealed record of each, and `parity/checker/` says how to start one.

## How it differs from GitHub's own run

GitHub has not run any step of PR 5, because it refuses to start jobs until the account's billing is settled. So [clean_run.py](runner/clean_run.py) reads the workflow of the commit and runs every step of it as it stands. The differences are the ones that [PR 2's page](https://github.com/windtf/invexalign/blob/3b7094cf985a026558ea5f5943a707fc1e42eec58f3837af9b8bfbdfd9cef369/pr2/README.md#how-it-differs-from-githubs-own-run) lists.

## Do it again

    runner/quiet.sh pr5c e0bf1912f2059a83971deb7df9d860e94017d0f0da36786723a07e1b9154f7c6 \
        3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34 \
        pr5.json attempt-ids verify recheck records,original-40,import

It needs Docker and the two images from the files in [runner](runner), as for [PR 2](https://github.com/windtf/invexalign/blob/3b7094cf985a026558ea5f5943a707fc1e42eec58f3837af9b8bfbdfd9cef369/pr2/README.md#do-it-again). [pr5.json](runner/pr5.json) has the jobs beside the workflow. The records and logs come into a folder `clean/pr5c` beside `runner`.
