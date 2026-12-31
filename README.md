# PR 5 at `aa64ed73`: the evidence for the second review, about archives that `collect` wrote over

The second review of PR 5 found that `checker.py collect` could replace an archive that is there already. This page has what the review asks for.

| | |
| --- | --- |
| Fixed commit | [`aa64ed7354ec1983611339954414bb16d9b6023804cd7c6a5ec3399098b34c06`](https://github.com/windtf/InvVexAlign/commit/aa64ed7354ec1983611339954414bb16d9b6023804cd7c6a5ec3399098b34c06) |
| The repair | [`9c626dd302608c2ab717bf5c95daa0c1bb6b75782f8393eed650dd83d9cdcb59`](https://github.com/windtf/InvVexAlign/commit/9c626dd302608c2ab717bf5c95daa0c1bb6b75782f8393eed650dd83d9cdcb59). One commit follows. It writes the finding down, and changes no program and no test |
| Reviewed commit | [`e0bf1912f2059a83971deb7df9d860e94017d0f0da36786723a07e1b9154f7c6`](https://github.com/windtf/InvVexAlign/commit/e0bf1912f2059a83971deb7df9d860e94017d0f0da36786723a07e1b9154f7c6) |
| Where it ran | Linux: new Ubuntu 24.04 containers, each with a new clone from GitHub, after `make setup`. **There was no Mac.** The first test still has to run there, on the fixed commit |

**On the reviewed commit, the second test fails on the usual file system, and both tests fail where capitals do not count. On the fixed commit, both pass in both places.**

## The two tests, before and after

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

## The other commands

| What the review asks for | What came out | Log |
| --- | --- | --- |
| `python -m pytest -q tests/test_parity_checker.py tests/test_parity_report.py` | 245 tests, and all pass. The log has a dot for each, because the project's settings add a second `-q`. Exit status 0 | [log](follow-up/logs/preserve/08-1-the-tests-of-the-checker-and-of-the-report.log) |
| `python parity/checker.py check` | `checker: main series, 59 of 59 attempted, 0 pending`. Exit status 0 | [log](follow-up/logs/preserve/09-2-python-parity-checker-py-check.log) |
| `python parity/report.py --check` | `report: up to date`. Exit status 0 | [log](follow-up/logs/preserve/10-3-python-parity-report-py-check.log) |
| `git diff --exit-code e0bf1912 HEAD -- parity/attempts parity/frozen.json parity/report.json docs/parity.md` | no difference. Exit status 0 | [log](follow-up/logs/preserve/11-4-git-diff-exit-code-e0bf1912-head-parity-attempts-parity-fr.log) |
| Beside what was asked: all tests of the checker, with their folders on ciopfs | 223 tests, and all pass. Exit status 0 | [log](follow-up/logs/capitals/06-all-tests-of-the-checker-on-this-commit-with-their-folders-o.log), [JUnit](follow-up/capitals-all.xml) |
| A row for each test and each parameter: what the old code did, what this code does, and the decision | 18 rows: 18 PASS. 14 of the tests fail on the old code, and 4 are controls | [PRESERVE.json](follow-up/PRESERVE.json), [log](follow-up/logs/preserve/12-the-finding-on-both-commits-with-a-row-for-each-test-and-eac.log) |

Nothing ran again that takes a launch or a benchmark. No test expectation and no result has changed.

## What the repair does

`collect` makes each new archive with `open("xb")`. The file system creates a file or refuses, whatever is at the place: a file, a link or a folder. If it refuses, `collect` stops with status 1:

    checker: 20270101T000000Z-paper_example-TRIAL is not packed, because its place is taken. Whatever is at 20270101T000000Z-paper_example-TRIAL.tar.xz stays as it is

The ledger, the published list and the frozen digests stay as they were. `collect` never opens an archive for writing a second time, and never removes one.

Two neighbours of the fault are closed as well:

- After such a stop, the next `collect` took the other archive and did not look at the folder of this machine that contradicts it. Now both have to give the same row of the ledger, or `collect` stops each time. A folder that agrees with its archive still changes nothing.
- `collect` compared the archives with the old ledger after it had written the new ones. Now it does so before, and also compares the folders before.

If the disk is full, a part of an archive can stay behind, as before. It counts for nothing: every command stops and names it, and the message says that the file has to go.

## What the new tests add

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

This page has the two jobs for the follow-up. The other jobs run on the same commit after them, and their logs will take the place of this page. On `e0bf1912`, the commit before the repair, [every job passed](https://github.com/windtf/InvVexAlign/blob/4fee3f82a7a512d2c0ba3a8b43e479a85c4b13c413993ee8f8b7f7df4c874ce3/README.md), with 6,153 of 6,153 tests. Since then, `src/` and the runs of our own tool have not changed.

## Do it again

    runner/quiet.sh pr5 aa64ed7354ec1983611339954414bb16d9b6023804cd7c6a5ec3399098b34c06 \
        3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34 \
        pr5.json preserve

It needs Docker and the two images from the files in [runner](runner), as for [PR 2](https://github.com/windtf/InvVexAlign/blob/3b7094cf985a026558ea5f5943a707fc1e42eec58f3837af9b8bfbdfd9cef369/pr2/README.md#do-it-again). [pr5.json](runner/pr5.json) has every command as it ran. The job on ciopfs has to mount a file system, so [clean_run_fuse.py](runner/clean_run_fuse.py) starts the same runner, and gives its containers `/dev/fuse` and the right to mount.

    python3 runner/clean_run_fuse.py aa64ed7354ec1983611339954414bb16d9b6023804cd7c6a5ec3399098b34c06 \
        3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34 \
        FOLDER --extra pr5.json --only capitals

## Every step of the two jobs

| Job | Step | Exit status | Seconds | Log | SHA-256 |
| --- | --- | --- | --- | --- | --- |
| preserve | Install the compiler and the AArch64 emulator | 0 | 12.8 | [log](follow-up/logs/preserve/01-install-the-compiler-and-the-aarch64-emulator.log) | `ecb8ecb345fc74966f7930beba61a65085b7cd693f3ee29c44359503a993068c` |
| preserve | Install the pinned packages and Bitwuzla | 0 | 29.9 | [log](follow-up/logs/preserve/02-install-the-pinned-packages-and-bitwuzla.log) | `327bf6c9a9be33435cec7b9fed922a111ff839e7e954152b131af0beef4be00e` |
| preserve | The two tests of the second review are in the file byte for byte as they came | 0 | 0.1 | [log](follow-up/logs/preserve/03-the-two-tests-of-the-second-review-are-in-the-file-byte-for-.log) | `ef60199bc13aeb9b02878d25a4a26bbc57d77653e4bebe7296ff7127c85ca1e4` |
| preserve | This file system: capitals count, so the first test cannot meet the collision here | 0 | 0.1 | [log](follow-up/logs/preserve/04-this-file-system-capitals-count-so-the-first-test-cannot-mee.log) | `24dca65a42a47fddc0cbed5a37d1e1a383be417ca71956e319ad0bb00ed26fe5` |
| preserve | Before: python -m pytest -vv tests/test_parity_checker.py -k test_collect_preserves, on e0bf1912 with the block of the review. The second test has to fail | 0 | 57.3 | [log](follow-up/logs/preserve/05-before-python-m-pytest-vv-tests-test-parity-checker-py-k-tes.log) | `aa740e36e7287b3c47e95267295358adef8c50cd84b1815954d37c77633e0eae` |
| preserve | After: the same command on this commit | 0 | 2.5 | [log](follow-up/logs/preserve/06-after-the-same-command-on-this-commit.log) | `e248dfbb04a8e9305b87fdc1143881056e5962d651ab922262a5b7167280e7ce` |
| preserve | Get the saved runs of our own tool, which the report needs | 0 | 1.4 | [log](follow-up/logs/preserve/07-get-the-saved-runs-of-our-own-tool-which-the-report-needs.log) | `e858bee5e6b9909e814a8c5e53fdd2148f0b2e96b0ddf589bf09c20c14f99301` |
| preserve | 1. The tests of the checker and of the report | 0 | 959.7 | [log](follow-up/logs/preserve/08-1-the-tests-of-the-checker-and-of-the-report.log) | `ef97758699219a6a56a3db981e22a8a79167c517f08ca1625c36fb50ffc13bed` |
| preserve | 2. python parity/checker.py check | 0 | 9.2 | [log](follow-up/logs/preserve/09-2-python-parity-checker-py-check.log) | `03a863bc8b1de29622050156c85f65d69f901cb1de855ec4e4363cbc3a0f2dc6` |
| preserve | 3. python parity/report.py --check | 0 | 922.3 | [log](follow-up/logs/preserve/10-3-python-parity-report-py-check.log) | `352eeef4ecf375739a5abf4edadc72c3dd20147250d7226307c5bf035f3a4208` |
| preserve | 4. git diff --exit-code e0bf1912 HEAD -- parity/attempts parity/frozen.json parity/report.json docs/parity.md | 0 | 0.1 | [log](follow-up/logs/preserve/11-4-git-diff-exit-code-e0bf1912-head-parity-attempts-parity-fr.log) | `fc3c9071ae9a3277f7a5e4982cb3692914db2db517ffbd3eafb8f4f81a67c743` |
| preserve | The finding on both commits, with a row for each test and each parameter | 0 | 63.2 | [log](follow-up/logs/preserve/12-the-finding-on-both-commits-with-a-row-for-each-test-and-eac.log) | `fba3169348b35789121225bc73dd845ef7dc034df084c0bcd248225770881d9e` |
| preserve | Nothing in the checkout has changed | 0 | 0.4 | [log](follow-up/logs/preserve/13-nothing-in-the-checkout-has-changed.log) | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| capitals | Install the pinned packages and Bitwuzla | 0 | 29.6 | [log](follow-up/logs/capitals/01-install-the-pinned-packages-and-bitwuzla.log) | `327bf6c9a9be33435cec7b9fed922a111ff839e7e954152b131af0beef4be00e` |
| capitals | The two tests of the second review are in the file byte for byte as they came | 0 | 0.1 | [log](follow-up/logs/capitals/02-the-two-tests-of-the-second-review-are-in-the-file-byte-for-.log) | `ef60199bc13aeb9b02878d25a4a26bbc57d77653e4bebe7296ff7127c85ca1e4` |
| capitals | A file system where capitals do not count, as on a Mac: ciopfs from Ubuntu | 0 | 6.7 | [log](follow-up/logs/capitals/03-a-file-system-where-capitals-do-not-count-as-on-a-mac-ciopfs.log) | `5cce2e959a20caba1179403c285cdc067cd4922d4436d33fd742e2c586c168dd` |
| capitals | Before: the two tests of the review on e0bf1912, with their folders on this file system. Both have to fail | 0 | 129.3 | [log](follow-up/logs/capitals/04-before-the-two-tests-of-the-review-on-e0bf1912-with-their-fo.log) | `03f520bbbca427856c5e84c2cd9b018c71a0f27e5c561d887a92c15386d963cc` |
| capitals | After: the same on this commit | 0 | 2.4 | [log](follow-up/logs/capitals/05-after-the-same-on-this-commit.log) | `ac61b522033be6912670105a6b24e555bba723055b6a44a0a3c0d0b070e3b29e` |
| capitals | All tests of the checker on this commit, with their folders on this file system | 0 | 57.4 | [log](follow-up/logs/capitals/06-all-tests-of-the-checker-on-this-commit-with-their-folders-o.log) | `e0ed299bd24a598bf5bf4e7848f74129fda6c5615ccea823594ee478b426a913` |
| capitals | Nothing in the checkout has changed | 0 | 0.4 | [log](follow-up/logs/capitals/07-nothing-in-the-checkout-has-changed.log) | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
