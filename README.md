# PR 5 at `e0bf1912`: the evidence for the review of `7c97046b`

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

## How the 96 fail on the reviewed commit

| What the old code does with the bad archives | Tests |
| --- | ---: |
| It works through the whole set to the end | 41 |
| It starts a launch, or judges the runs of our own tool | 28 |
| It writes into the folder with the evidence | 8 |
| It stops, but for another reason, such as a ledger that does not fit | 19 |

## What the repair does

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

## Every step of this job

| Step | Exit status | Seconds | Log | SHA-256 |
| --- | --- | --- | --- | --- |
| Install the compiler and the AArch64 emulator | 0 | 14.4 | [log](review/logs/attempt-ids/01-install-the-compiler-and-the-aarch64-emulator.log) | `ffba1fef7bbe3ed27586415b9fd9be6f06e06cd6f0ce6d80fb431745c6c236a4` |
| Install the pinned packages and Bitwuzla | 0 | 30.9 | [log](review/logs/attempt-ids/02-install-the-pinned-packages-and-bitwuzla.log) | `327bf6c9a9be33435cec7b9fed922a111ff839e7e954152b131af0beef4be00e` |
| The tests of the review are in the file byte for byte as they came | 0 | 0.1 | [log](review/logs/attempt-ids/03-the-tests-of-the-review-are-in-the-file-byte-for-byte-as-the.log) | `1ad659e5e9ad2c86a5467cade71a510613892f50be04e55e2ca14679928bbf6f` |
| Before: the 97 tests of the review on 7c97046b, in a checkout of its own. 96 have to fail, and the valid retry has to pass | 0 | 33.2 | [log](review/logs/attempt-ids/04-before-the-97-tests-of-the-review-on-7c97046b-in-a-checkout-.log) | `8c69b686b171e34f5d6ac14d91cd74bb9f158d940c4c36176a31d73db5471f70` |
| After: the same 97 tests on this commit | 0 | 22.6 | [log](review/logs/attempt-ids/05-after-the-same-97-tests-on-this-commit.log) | `f0c85c19d4bf57ef5b0b60523900f6814cf9ef906c3350e94a8ade26ff132be7` |
| Get the saved runs of our own tool, which the report needs | 0 | 1.7 | [log](review/logs/attempt-ids/06-get-the-saved-runs-of-our-own-tool-which-the-report-needs.log) | `e858bee5e6b9909e814a8c5e53fdd2148f0b2e96b0ddf589bf09c20c14f99301` |
| 1. python -m pytest -q tests/test_parity_checker.py tests/test_parity_report.py | 0 | 927.6 | [log](review/logs/attempt-ids/07-1-python-m-pytest-q-tests-test-parity-checker-py-tests-test-.log) | `427be7867cc0c0978db9c62df8e4713718848535e82a055439c3f41da4134c43` |
| 2. python parity/checker.py check | 0 | 7.4 | [log](review/logs/attempt-ids/08-2-python-parity-checker-py-check.log) | `03a863bc8b1de29622050156c85f65d69f901cb1de855ec4e4363cbc3a0f2dc6` |
| 3. python parity/report.py --check | 0 | 840.2 | [log](review/logs/attempt-ids/09-3-python-parity-report-py-check.log) | `352eeef4ecf375739a5abf4edadc72c3dd20147250d7226307c5bf035f3a4208` |
| 4. git diff --exit-code, from the reviewed commit to this one, for the files with the evidence | 0 | 0.1 | [log](review/logs/attempt-ids/10-4-git-diff-exit-code-from-the-reviewed-commit-to-this-one-fo.log) | `fc3c9071ae9a3277f7a5e4982cb3692914db2db517ffbd3eafb8f4f81a67c743` |
| 76 different launches, 59 results, nothing pending, three proofs, and the other 56 results as in the reviewed commit | 0 | 9.6 | [log](review/logs/attempt-ids/11-76-different-launches-59-results-nothing-pending-three-proof.log) | `593e13c1a1fed87c3521e410ea3175f39e2f45de6819dba9fc75437bf20ea6e5` |
| The finding on both commits: the 97 tests and the 34 about its neighbours, with a row for each test and each parameter | 0 | 43.8 | [log](review/logs/attempt-ids/12-the-finding-on-both-commits-the-97-tests-and-the-34-about-it.log) | `946e0f78f28b13f2a61018b017739db87ac9d1e6e0bf7f45eeab546d73befda4` |
| Nothing in the checkout has changed | 0 | 0.7 | [log](review/logs/attempt-ids/13-nothing-in-the-checkout-has-changed.log) | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

## The complete workflow

This page has the job for the review. All other jobs run on the same commit after it, and their logs will take the place of this page. On `7c97046b`, the commit before the repair, [all of them passed](https://github.com/windtf/InvVexAlign/blob/4ade4a8af07669b39609a0ba4e2b6185c141e05b85ff72fc026319c5f34a8e36/README.md). Since then, `src/` and the runs of our own tool have not changed.

## Do it again

    runner/quiet.sh pr5 e0bf1912f2059a83971deb7df9d860e94017d0f0da36786723a07e1b9154f7c6 \
        3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34 \
        pr5.json attempt-ids

It needs Docker and the two images from the files in [runner](runner), as for [PR 2](https://github.com/windtf/InvVexAlign/blob/3b7094cf985a026558ea5f5943a707fc1e42eec58f3837af9b8bfbdfd9cef369/pr2/README.md#do-it-again). [pr5.json](runner/pr5.json) has this job under `attempt-ids`, with every command as it ran.
