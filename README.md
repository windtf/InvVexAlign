# PR 5 at `aa64ed73`: the evidence

Everything here is about PR 5, *Run the authors' own checker on all 59 comparisons, and pin the list of its launches*:

| | |
| --- | --- |
| Commit | [`aa64ed7354ec1983611339954414bb16d9b6023804cd7c6a5ec3399098b34c06`](https://github.com/windtf/InvVexAlign/commit/aa64ed7354ec1983611339954414bb16d9b6023804cd7c6a5ec3399098b34c06) |
| Base | `3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34`, the last commit of PR 4. `main` has the same files |
| Checkout | a new clone from GitHub for each job, with no changed or extra file before the first step. After the last step, `docs/benchmark.md` differs in the job `original-40`, where `make report` wrote down the times of its own run. So do the eight files of `parity/validated` in the job `records`, which made its own record of each check. They differ from the committed ones only in the commit that checked and in the time |

**Everything that the two reviews of this pull request ask for passes on this commit, and so does the whole workflow.** The verifier is the one of PR 4: no file in `src/` differs. There was no Mac here. [The review of `e0bf1912`](#the-review-of-e0bf1912), below, says what ran in its place.

## The review of `e0bf1912`

The second review of PR 5 found that `checker.py collect` could replace an archive that is there already.

| | |
| --- | --- |
| Fixed commit | [`aa64ed7354ec1983611339954414bb16d9b6023804cd7c6a5ec3399098b34c06`](https://github.com/windtf/InvVexAlign/commit/aa64ed7354ec1983611339954414bb16d9b6023804cd7c6a5ec3399098b34c06) |
| The repair | [`9c626dd302608c2ab717bf5c95daa0c1bb6b75782f8393eed650dd83d9cdcb59`](https://github.com/windtf/InvVexAlign/commit/9c626dd302608c2ab717bf5c95daa0c1bb6b75782f8393eed650dd83d9cdcb59). One commit follows. It writes the finding down, and changes no program and no test |
| Reviewed commit | [`e0bf1912f2059a83971deb7df9d860e94017d0f0da36786723a07e1b9154f7c6`](https://github.com/windtf/InvVexAlign/commit/e0bf1912f2059a83971deb7df9d860e94017d0f0da36786723a07e1b9154f7c6) |
| Where it ran | Linux: new Ubuntu 24.04 containers, each with a new clone from GitHub, after `make setup`. **There was no Mac.** The first test still has to run there, on the fixed commit |

**On the reviewed commit, the second test fails on the usual file system, and both tests fail where capitals do not count. On the fixed commit, both pass in both places.**

### The two tests, before and after

The command is `python -m pytest -vv tests/test_parity_checker.py -k test_collect_preserves`, each time with the block of the review as it came: 75 lines, SHA-256 `0b7247fad813142453387f4e9d0c97e08ab5ad7ec20b9710d631e612e11f336e` ([check](follow-up/logs/preserve/03-the-two-tests-of-the-second-review-are-in-the-file-byte-for-.log), [the block](follow-up/tests-of-the-review.txt)).

| File system | Commit | First test, two names that differ in capitals | Second test, another writer after the scan | Log |
| --- | --- | --- | --- | --- |
| The usual one of the container, where capitals count | `e0bf1912` | passes. The names are two files, so this is only a control | **fails**: the archive of the other writer was replaced | [log](follow-up/logs/preserve/05-before-python-m-pytest-vv-tests-test-parity-checker-py-k-tes.log), [JUnit](follow-up/before.xml) |
| | `aa64ed73` | passes, and both launches are kept | passes | [log](follow-up/logs/preserve/06-after-the-same-command-on-this-commit.log), [JUnit](follow-up/after.xml) |
| ciopfs, where capitals do not count | `e0bf1912` | **fails**: the published archive holds the second launch | **fails**, as above | [log](follow-up/logs/capitals/04-before-the-two-tests-of-the-review-on-e0bf1912-with-their-fo.log), [JUnit](follow-up/capitals-before.xml) |
| | `aa64ed73` | passes. `collect` stops and names the launch, and no byte has changed | passes | [log](follow-up/logs/capitals/05-after-the-same-on-this-commit.log), [JUnit](follow-up/capitals-after.xml) |

[ciopfs](https://launchpad.net/ubuntu/+source/ciopfs) is a file system for Linux that comes with Ubuntu. Like the one of a Mac, it keeps the capitals of a name, and does not count them when it looks for a file. [The log](follow-up/logs/capitals/03-a-file-system-where-capitals-do-not-count-as-on-a-mac-ciopfs.log) shows how it was mounted, and that `Trial` and `TRIAL` are one file there and not elsewhere. Only the folders of the tests were on it.

Each log ends with the lines of the first test that ran. [A small plugin](follow-up/which_branch.py) for pytest notes them. On ciopfs, at the fixed commit:

```
ran   902 if other.exists():
ran   903     assert other.samefile(original)
ran   904     try:
ran   905         with pytest.raises(SystemExit) as stopped:
ran   906             said("collect")
      907     finally:
ran   908         assert identity_files(small.parent) == before
ran   909     assert alternate in str(stopped.value)
      910 else:
      911     assert said("collect") == 0
      912     assert original.read_bytes() == first
      913     assert other.read_bytes() == checker.pack(fresh)
```

And on the usual file system:

```
ran   902 if other.exists():
      903     assert other.samefile(original)
      904     try:
      905         with pytest.raises(SystemExit) as stopped:
      906             said("collect")
      907     finally:
      908         assert identity_files(small.parent) == before
      909     assert alternate in str(stopped.value)
      910 else:
ran   911     assert said("collect") == 0
ran   912     assert original.read_bytes() == first
ran   913     assert other.read_bytes() == checker.pack(fresh)
```

### The other commands

| What the review asks for | What came out | Log |
| --- | --- | --- |
| `python -m pytest -q tests/test_parity_checker.py tests/test_parity_report.py` | 245 tests, and all pass. The log has a dot for each, because the project's settings add a second `-q`. Exit status 0 | [log](follow-up/logs/preserve/08-1-the-tests-of-the-checker-and-of-the-report.log) |
| `python parity/checker.py check` | `checker: main series, 59 of 59 attempted, 0 pending`. Exit status 0 | [log](follow-up/logs/preserve/09-2-python-parity-checker-py-check.log) |
| `python parity/report.py --check` | `report: up to date`. Exit status 0 | [log](follow-up/logs/preserve/10-3-python-parity-report-py-check.log) |
| `git diff --exit-code e0bf1912 HEAD -- parity/attempts parity/frozen.json parity/report.json docs/parity.md` | no difference. Exit status 0 | [log](follow-up/logs/preserve/11-4-git-diff-exit-code-e0bf1912-head-parity-attempts-parity-fr.log) |
| Beside what was asked: all tests of the checker, with their folders on ciopfs | 223 tests, and all pass. Exit status 0 | [log](follow-up/logs/capitals/06-all-tests-of-the-checker-on-this-commit-with-their-folders-o.log), [JUnit](follow-up/capitals-all.xml) |
| A row for each test and each parameter: what the old code did, what this code does, and the decision | 18 rows: 18 PASS. 14 of the tests fail on the old code, and 4 are controls | [PRESERVE.json](follow-up/PRESERVE.json), [log](follow-up/logs/preserve/12-the-finding-on-both-commits-with-a-row-for-each-test-and-eac.log) |

Nothing ran again that takes a launch or a benchmark. No test expectation and no result has changed.

### What the repair does

`collect` makes each new archive with `open("xb")`. The file system creates a file or refuses, whatever is at the place: a file, a link or a folder. If it refuses, `collect` stops with status 1:

    checker: 20270101T000000Z-paper_example-TRIAL is not packed, because its place is taken. Whatever is at 20270101T000000Z-paper_example-TRIAL.tar.xz stays as it is

The ledger, the published list and the frozen digests stay as they were. `collect` never opens an archive for writing a second time, and never removes one.

Two neighbours of the fault are closed as well:

- After such a stop, the next `collect` took the other archive and did not look at the folder of this machine that contradicts it. Now both have to give the same row of the ledger, or `collect` stops each time. A folder that agrees with its archive still changes nothing.
- `collect` compared the archives with the old ledger after it had written the new ones. Now it does so before, and also compares the folders before.

If the disk is full, a part of an archive can stay behind, as before. It counts for nothing: every command stops and names it, and the message says that the file has to go.

### What the new tests add

| Test | What it does |
| --- | --- |
| `test_a_place_that_is_taken_stays_as_it_is`, six rows | After `collect` has looked, a second name of a published archive turns up at the place, or a link to one, a link to nothing, a folder, an empty file, or the very same archive. The first row is what a Mac makes of two names that differ only in capitals, and it runs on every system |
| `test_somebody_takes_the_place_at_the_very_last_moment` | The other archive appears right before the call that makes the new file, whichever call that is. A repair that only looks once more before it writes passes the test of the review, and fails this one |
| `test_several_collect_at_once_and_one_gets_the_place` | Four processes have all seen that the place is free. One of them gets it, and three stop |
| `test_one_place_is_taken_and_two_are_free` | Three launches wait, and the place of the second one is taken |
| `test_a_folder_that_contradicts_its_pack_stops_every_collect`, four rows | The folder has another answer than the archive, another reason, another launch, or no request |
| `test_a_pack_that_somebody_exchanged_stops_collect_before_it_writes` | An archive on record has other bytes, and a new launch waits. It is not packed |
| `test_a_write_that_is_cut_off_is_no_pack` | The system allows only 4,096 bytes |
| `test_a_folder_that_agrees_with_its_pack_changes_nothing`, four rows | The controls: a launch that has its archive is collected again |

`make review FINDING=PRESERVE` repeats 18 of these rows on both commits: 14 fail on the old one, and four are controls.

## The complete workflow

| What was asked for | What came out | Log |
| --- | --- | --- |
| Setup, Appendix A, fixtures, lint | all end with status 0 | [final](#final) |
| All tests | 6,177 ran, 6,177 passed, none was skipped. 4,010 seconds | [log](final/logs/verify/06-test.log), [each test with its time](final/tests.json), [JUnit](final/tests.xml), [the names that pytest collects](final/logs/verify/10-the-names-of-all-tests.log) |
| Each extra package in an environment of its own | status 0 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| The demonstration of the tool | status 0 | [log](final/logs/verify/08-run-the-demonstration.log) |
| The new and the committed bit-flip proofs, checked on a second system that has only Python and the solver | all four are accepted: 119, 89, 101 and 77 obligations hold | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| Every launch of the authors' checker, judged again from its sealed record, and held against the ledger and the pinned list | 76 launches, 59 of the 59 comparisons attempted, none pending | [log](final/logs/import/06-every-launch-of-the-authors-checker-judged-again-from-its-se.log) |
| All 202 published runs of this tool, judged afresh | all hold, as in PR 4 | [log](final/logs/records/06-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| The review of `7c97046b`, about two archives with one attempt ID: its 97 tests on that commit and on this one, and its other checks | on `7c97046b`, 96 fail and the control passes. Here, all 97 pass. Each of the 131 rows about it says PASS | [before](final/logs/attempt-ids/04-before-the-97-tests-of-the-review-on-7c97046b-in-a-checkout-.log), [after](final/logs/attempt-ids/05-after-the-same-97-tests-on-this-commit.log), [76 launches and their results](final/logs/attempt-ids/11-76-different-launches-59-results-nothing-pending-three-proof.log), [the rows](final/review/IDENTITY.json). [The page for `e0bf1912`](https://github.com/windtf/InvVexAlign/blob/4fee3f82a7a512d2c0ba3a8b43e479a85c4b13c413993ee8f8b7f7df4c874ce3/README.md) says more about them |
| The project's own 40 cases | compared name by name, 40 of 40 give the outcome that they gave before this work | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |
| The import made again, P01 to P06, and the 59 comparisons with the tool as it was before | no difference | [import](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |

## What the other tests of this pull request show

They stand beside the ones of the two reviews in [`tests/test_parity_checker.py`](https://github.com/windtf/invexalign/blob/aa64ed7354ec1983611339954414bb16d9b6023804cd7c6a5ec3399098b34c06/tests/test_parity_checker.py), and `7c97046b` had them already. Each works on a copy of the ledger, the list and the records.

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
| `verify` | Install the compiler and the AArch64 emulator | 0 | 15.7 | [log](final/logs/verify/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `verify` | Install the pinned packages and Bitwuzla | 0 | 28.6 | [log](final/logs/verify/02-install-the-pinned-packages-and-bitwuzla.log) |
| `verify` | Run both cases of Appendix A | 0 | 0.2 | [log](final/logs/verify/03-run-both-cases-of-appendix-a.log) |
| `verify` | Rebuild the fixtures and compare | 0 | 4.4 | [log](final/logs/verify/04-rebuild-the-fixtures-and-compare.log) |
| `verify` | Lint | 0 | 0.3 | [log](final/logs/verify/05-lint.log) |
| `verify` | Test | 0 | 4009.6 | [log](final/logs/verify/06-test.log) |
| `verify` | Try each extra in an environment of its own | 0 | 77.7 | [log](final/logs/verify/07-try-each-extra-in-an-environment-of-its-own.log) |
| `verify` | Run the demonstration | 0 | 42.9 | [log](final/logs/verify/08-run-the-demonstration.log) |
| `verify` | What this job ran on (added) | 0 | 0.8 | [log](final/logs/verify/09-what-this-job-ran-on.log) |
| `verify` | The names of all tests (added) | 0 | 11.2 | [log](final/logs/verify/10-the-names-of-all-tests.log) |
| `recheck` | Make sure that angr and Z3 are absent | 0 | 0.3 | [log](final/logs/recheck/01-make-sure-that-angr-and-z3-are-absent.log) |
| `recheck` | Check the saved proofs again | 0 | 21.4 | [log](final/logs/recheck/02-check-the-saved-proofs-again.log) |
| `recheck` | What this job ran on (added) | 0 | 0.3 | [log](final/logs/recheck/03-what-this-job-ran-on.log) |
| `attempt-ids` | Install the compiler and the AArch64 emulator (added) | 0 | 44.2 | [log](final/logs/attempt-ids/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `attempt-ids` | Install the pinned packages and Bitwuzla (added) | 0 | 35.0 | [log](final/logs/attempt-ids/02-install-the-pinned-packages-and-bitwuzla.log) |
| `attempt-ids` | The tests of the review are in the file byte for byte as they came (added) | 0 | 0.2 | [log](final/logs/attempt-ids/03-the-tests-of-the-review-are-in-the-file-byte-for-byte-as-the.log) |
| `attempt-ids` | Before: the 97 tests of the review on 7c97046b, in a checkout of its own. 96 have to fail, and the valid retry has to pass (added) | 0 | 32.4 | [log](final/logs/attempt-ids/04-before-the-97-tests-of-the-review-on-7c97046b-in-a-checkout-.log) |
| `attempt-ids` | After: the same 97 tests on this commit (added) | 0 | 22.2 | [log](final/logs/attempt-ids/05-after-the-same-97-tests-on-this-commit.log) |
| `attempt-ids` | Get the saved runs of our own tool, which the report needs (added) | 0 | 1.9 | [log](final/logs/attempt-ids/06-get-the-saved-runs-of-our-own-tool-which-the-report-needs.log) |
| `attempt-ids` | 1. python -m pytest -q tests/test_parity_checker.py tests/test_parity_report.py (added) | 0 | 1096.5 | [log](final/logs/attempt-ids/07-1-python-m-pytest-q-tests-test-parity-checker-py-tests-test-.log) |
| `attempt-ids` | 2. python parity/checker.py check (added) | 0 | 8.8 | [log](final/logs/attempt-ids/08-2-python-parity-checker-py-check.log) |
| `attempt-ids` | 3. python parity/report.py --check (added) | 0 | 947.0 | [log](final/logs/attempt-ids/09-3-python-parity-report-py-check.log) |
| `attempt-ids` | 4. git diff --exit-code, from the reviewed commit to this one, for the files with the evidence (added) | 0 | 0.1 | [log](final/logs/attempt-ids/10-4-git-diff-exit-code-from-the-reviewed-commit-to-this-one-fo.log) |
| `attempt-ids` | 76 different launches, 59 results, nothing pending, three proofs, and the other 56 results as in the reviewed commit (added) | 0 | 9.3 | [log](final/logs/attempt-ids/11-76-different-launches-59-results-nothing-pending-three-proof.log) |
| `attempt-ids` | The finding on both commits: the 97 tests and the 34 about its neighbours, with a row for each test and each parameter (added) | 0 | 51.0 | [log](final/logs/attempt-ids/12-the-finding-on-both-commits-the-97-tests-and-the-34-about-it.log) |
| `attempt-ids` | Nothing in the checkout has changed (added) | 0 | 9.1 | [log](final/logs/attempt-ids/13-nothing-in-the-checkout-has-changed.log) |
| `records` | Install the compiler and the AArch64 emulator (added) | 0 | 14.6 | [log](final/logs/records/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `records` | Install the pinned packages and Bitwuzla (added) | 0 | 30.8 | [log](final/logs/records/02-install-the-pinned-packages-and-bitwuzla.log) |
| `records` | The files that the second and the third review pin, against their digests (added) | 0 | 0.2 | [log](final/logs/records/03-the-files-that-the-second-and-the-third-review-pin-against-t.log) |
| `records` | The report agrees with the records (added) | 0 | 621.3 | [log](final/logs/records/04-the-report-agrees-with-the-records.log) |
| `records` | Get the packed files from the other branches, each by its commit and its digest (added) | 0 | 2.1 | [log](final/logs/records/05-get-the-packed-files-from-the-other-branches-each-by-its-com.log) |
| `records` | Every published run, unpacked, judged afresh, and held against the record of the last check (added) | 0 | 658.3 | [log](final/logs/records/06-every-published-run-unpacked-judged-afresh-and-held-against-.log) |
| `records` | The commands of the review for R12, on the series m4 in this clone (added) | 0 | 658.1 | [log](final/logs/records/07-the-commands-of-the-review-for-r12-on-the-series-m4-in-this-.log) |
| `original-40` | Install the compiler and the AArch64 emulator (added) | 0 | 44.2 | [log](final/logs/original-40/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `original-40` | Install the pinned packages and Bitwuzla (added) | 0 | 32.8 | [log](final/logs/original-40/02-install-the-pinned-packages-and-bitwuzla.log) |
| `original-40` | Run the project's own 40 cases (added) | 0 | 2220.6 | [log](final/logs/original-40/03-run-the-project-s-own-40-cases.log) |
| `original-40` | Compare their outcomes, name by name, with those from before this work (added) | 0 | 0.2 | [log](final/logs/original-40/04-compare-their-outcomes-name-by-name-with-those-from-before-t.log) |
| `import` | Install the compiler and the AArch64 emulator (added) | 0 | 14.1 | [log](final/logs/import/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `import` | Install the pinned packages and Bitwuzla (added) | 0 | 31.7 | [log](final/logs/import/02-install-the-pinned-packages-and-bitwuzla.log) |
| `import` | Make the import again, build the programs again with the old compilers, and run P01 to P06 (added) | 0 | 1257.8 | [log](final/logs/import/03-make-the-import-again-build-the-programs-again-with-the-old-.log) |
| `import` | P01 to P06, test by test (added) | 0 | 4.4 | [log](final/logs/import/04-p01-to-p06-test-by-test.log) |
| `import` | The 59 comparisons with the tool as it was before this work (added) | 0 | 33.2 | [log](final/logs/import/05-the-59-comparisons-with-the-tool-as-it-was-before-this-work.log) |
| `import` | Every launch of the authors' checker, judged again from its sealed record, and held against the ledger and the pinned list (added) | 0 | 7.8 | [log](final/logs/import/06-every-launch-of-the-authors-checker-judged-again-from-its-se.log) |
| `import` | How many of the 59 runs of the authors' checker are here, and what is pending (added) | 0 | 0.5 | [log](final/logs/import/07-how-many-of-the-59-runs-of-the-authors-checker-are-here-and-.log) |
| `preserve` | Install the compiler and the AArch64 emulator (added) | 0 | 12.8 | [log](final/logs/preserve/01-install-the-compiler-and-the-aarch64-emulator.log) |
| `preserve` | Install the pinned packages and Bitwuzla (added) | 0 | 29.9 | [log](final/logs/preserve/02-install-the-pinned-packages-and-bitwuzla.log) |
| `preserve` | The two tests of the second review are in the file byte for byte as they came (added) | 0 | 0.1 | [log](final/logs/preserve/03-the-two-tests-of-the-second-review-are-in-the-file-byte-for-.log) |
| `preserve` | This file system: capitals count, so the first test cannot meet the collision here (added) | 0 | 0.1 | [log](final/logs/preserve/04-this-file-system-capitals-count-so-the-first-test-cannot-mee.log) |
| `preserve` | Before: python -m pytest -vv tests/test_parity_checker.py -k test_collect_preserves, on e0bf1912 with the block of the review. The second test has to fail (added) | 0 | 57.3 | [log](final/logs/preserve/05-before-python-m-pytest-vv-tests-test-parity-checker-py-k-tes.log) |
| `preserve` | After: the same command on this commit (added) | 0 | 2.5 | [log](final/logs/preserve/06-after-the-same-command-on-this-commit.log) |
| `preserve` | Get the saved runs of our own tool, which the report needs (added) | 0 | 1.4 | [log](final/logs/preserve/07-get-the-saved-runs-of-our-own-tool-which-the-report-needs.log) |
| `preserve` | 1. The tests of the checker and of the report (added) | 0 | 959.7 | [log](final/logs/preserve/08-1-the-tests-of-the-checker-and-of-the-report.log) |
| `preserve` | 2. python parity/checker.py check (added) | 0 | 9.2 | [log](final/logs/preserve/09-2-python-parity-checker-py-check.log) |
| `preserve` | 3. python parity/report.py --check (added) | 0 | 922.3 | [log](final/logs/preserve/10-3-python-parity-report-py-check.log) |
| `preserve` | 4. git diff --exit-code e0bf1912 HEAD -- parity/attempts parity/frozen.json parity/report.json docs/parity.md (added) | 0 | 0.1 | [log](final/logs/preserve/11-4-git-diff-exit-code-e0bf1912-head-parity-attempts-parity-fr.log) |
| `preserve` | The finding on both commits, with a row for each test and each parameter (added) | 0 | 63.2 | [log](final/logs/preserve/12-the-finding-on-both-commits-with-a-row-for-each-test-and-eac.log) |
| `preserve` | Nothing in the checkout has changed (added) | 0 | 0.4 | [log](final/logs/preserve/13-nothing-in-the-checkout-has-changed.log) |
| `capitals` | Install the pinned packages and Bitwuzla (added) | 0 | 29.6 | [log](final/logs/capitals/01-install-the-pinned-packages-and-bitwuzla.log) |
| `capitals` | The two tests of the second review are in the file byte for byte as they came (added) | 0 | 0.1 | [log](final/logs/capitals/02-the-two-tests-of-the-second-review-are-in-the-file-byte-for-.log) |
| `capitals` | A file system where capitals do not count, as on a Mac: ciopfs from Ubuntu (added) | 0 | 6.7 | [log](final/logs/capitals/03-a-file-system-where-capitals-do-not-count-as-on-a-mac-ciopfs.log) |
| `capitals` | Before: the two tests of the review on e0bf1912, with their folders on this file system. Both have to fail (added) | 0 | 129.3 | [log](final/logs/capitals/04-before-the-two-tests-of-the-review-on-e0bf1912-with-their-fo.log) |
| `capitals` | After: the same on this commit (added) | 0 | 2.4 | [log](final/logs/capitals/05-after-the-same-on-this-commit.log) |
| `capitals` | All tests of the checker on this commit, with their folders on this file system (added) | 0 | 57.4 | [log](final/logs/capitals/06-all-tests-of-the-checker-on-this-commit-with-their-folders-o.log) |
| `capitals` | Nothing in the checkout has changed (added) | 0 | 0.4 | [log](final/logs/capitals/07-nothing-in-the-checkout-has-changed.log) |

`final/artifacts.tar.xz`: 1,225,584 bytes, SHA-256 `45bbd76695c1ca0677bfc7793f84f8de7b3a0950204ea8bb50c43e3afa9beeda`

`final/tests.xml`: 4,608,260 bytes, SHA-256 `e90ad64182d18632afeb947de971aeef65db29a2f58afd170e7388ea5fb89d03`

`final/tests.json`: 879,034 bytes, SHA-256 `0b5622ac68028c35e1fa202376d3e7477ffd6d0d9a34546a8fa14997321f58ae`

`final/summary.json`: 50,662 bytes, SHA-256 `198b1299917901070d2f9f1f47f2ba00b7609cceb00ebeb0a2d4d80e90694934`

## Where it ran

Ubuntu 24.04.5 LTS in new containers, on Linux 6.18.44 with an Intel Xeon at 2.10 GHz, four cores, and 16 GB of memory. Python 3.12.3, clang, lld and llvm 18.1.3, GCC 13.3.0, qemu-user 8.2.2, Unicorn 2.1.4, Bitwuzla 0.11.1. Processes can be watched (`ptrace`), and the debug registers work. [The log](final/logs/verify/09-what-this-job-ran-on.log) has all packages with their versions, the processor's features and what the kernel allows.

| | SHA-256 |
| --- | --- |
| `requirements.lock` | `17a5221b2fed21b9fe51f08b3d2ee7c31d86a5f6fc4bf0c5de025f84fa08d814` |
| The program Bitwuzla 0.11.1 | `050b8eaa325a867150b0f0a357aa8c18f38e6dc379862bcc9c05e1aa53cc7e33` |

The jobs `capitals` and `preserve` came first. Then `verify`, `recheck` and `attempt-ids` ran one after another, and the last three jobs next to each other. Trials and tests for the later pull requests ran on the same machine at the same time, with a smaller share of its processors.

The runs of the authors' checker themselves are not part of this. They took 27.7 hours, in a container of their own with the authors' image, one core for each. `parity/attempts` has the sealed record of each, and `parity/checker/` says how to start one.

## How it differs from GitHub's own run

GitHub has not run any step of PR 5, because it refuses to start jobs until the account's billing is settled. So [clean_run.py](runner/clean_run.py) reads the workflow of the commit and runs every step of it as it stands. The differences are the ones that [PR 2's page](https://github.com/windtf/invexalign/blob/3b7094cf985a026558ea5f5943a707fc1e42eec58f3837af9b8bfbdfd9cef369/pr2/README.md#how-it-differs-from-githubs-own-run) lists.

## Do it again

    runner/quiet.sh pr5d aa64ed7354ec1983611339954414bb16d9b6023804cd7c6a5ec3399098b34c06 \
        3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34 \
        pr5.json preserve verify recheck attempt-ids records,original-40,import

It needs Docker and the two images from the files in [runner](runner), as for [PR 2](https://github.com/windtf/invexalign/blob/3b7094cf985a026558ea5f5943a707fc1e42eec58f3837af9b8bfbdfd9cef369/pr2/README.md#do-it-again). [pr5.json](runner/pr5.json) has the jobs beside the workflow. The records and logs come into a folder `clean/pr5d` beside `runner`. The job on ciopfs has to mount a file system, so [clean_run_fuse.py](runner/clean_run_fuse.py) starts the same runner, and gives its containers `/dev/fuse` and the right to mount:

    python3 runner/clean_run_fuse.py aa64ed7354ec1983611339954414bb16d9b6023804cd7c6a5ec3399098b34c06 \
        3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34 \
        clean/pr5d --extra pr5.json --only capitals
