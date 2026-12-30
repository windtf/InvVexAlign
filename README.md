# The third review and its follow-up: saved evidence

This page answers *InvVexAlign-PR2-A5-Follow-up.md* and the review before it, *InvVexAlign-PR-Review-3-Saved-Evidence.md*. [The page about PR 2](pr2/README.md) and [the one about PR 3](pr3/README.md) have all logs. Each has the whole workflow on exactly the commit in the table, your programs on the old code and on the new, and every replay command of the follow-up on both ([PR 2](pr2/replays.md), [PR 3](pr3/replays.md)).

A program made this page from the logs and records on this branch and in the pull requests ([how](runner/handoff.py)), and it stops if a decision does not follow from them. [handoff.json](handoff.json) has the same for another program: one row for every test and every parameter, with the commits, the change, what stayed as it was, the commands, both exit statuses, both decisions, the control, and the place of the raw evidence.

This branch holds logs and nothing else, and shares no history with the code.

## Decisions

| Finding | PR 2 | PR 3 |
| --- | --- | --- |
| **A**, a saved output contradicts its own witness | **PASS**. | **PASS**. |
| **A5**, follow-up: another file about the same input is forgotten when one file is replayed | **PASS**. | **PASS**. |
| **B**, a cached verdict can suppress a real run | It has no benchmark accounting | **PASS**. |
| **C**, a lost launch passes a full check | It has no benchmark accounting | **PASS**. |

| Pull request | Commit that you reviewed | Commit now | Its base now | Logs of the whole workflow |
| --- | --- | --- | --- | --- |
| [PR 2](https://github.com/windtf/invexalign/pull/2), the foundations | `15078a081df42a4841ec1b334b2ec5ac5a62b245f91c2490aa5c47d0dbb4cf42`, then `f344b72e355efe40bcfa344b7e31e4028cb013fae02e6605628310b34cfae70f` | `372fc8d4c0c8bde56ce0efbbb5a63ccd33fe5067969d9546cb3536e1e3a0c802` | `815e4b4c47e70568e1c6949d9fc1fd23f56e01d12900d63223fd19750ce7ce0d`, `main` with PR 1 | [all steps](pr2/README.md) |
| [PR 3](https://github.com/windtf/invexalign/pull/3), the verifier | `b56f3b99bc4f0a81fb7b9b7f3a41976812b4a25efbd2852aac7a6899ccc97da5` | `74a7285ac60d8b511af069b956f00ddb17b7229d02fce686f31b1cf753b53e69` | `372fc8d4c0c8bde56ce0efbbb5a63ccd33fe5067969d9546cb3536e1e3a0c802`, PR 2 | [all steps](pr3/README.md) |

## The groups of tests

*Fail on the reviewed commit* means that the same test ran there and noticed the defect. A *control* has to pass on both commits. It shows that the others do not fail because something is broken. Each link leads to a page with a line for every parameter. The reviewed commit of A5a and A5b is `f344b72e`. For the others it is the first one in the table above.

| Group | What changes | PR 2 | PR 3 |
| --- | --- | --- | --- |
| **A1**, R11.5 | Nothing. The five commands meet the witness as `verify --native` wrote it | **PASS**. [1 test: 1 is a control](pr2/final/review/A.md) | **PASS**. [1 test: 1 is a control](pr3/final/review/A.md) |
| **A2**, R11.5 | One bit of a saved return value, of the processor or of Unicorn, on the left or on the right, with the good row before or after it | **PASS**. [8 tests: 8 fail on the reviewed commit](pr2/final/review/A.md) | **PASS**. [8 tests: 8 fail on the reviewed commit](pr3/final/review/A.md) |
| **A3**, R11.5 | One byte of the buffer in a row that agrees, the whole output of a row, or one field of it | **PASS**. [18 tests: 16 fail on the reviewed commit, 2 were refused there already](pr2/final/review/A.md) | **PASS**. [18 tests: 16 fail on the reviewed commit, 2 were refused there already](pr3/final/review/A.md) |
| **A4**, R11.5 | The lifted code is called independent, a row says what no run can leave behind, or an engine was really skipped | **PASS**. [29 tests: 22 fail on the reviewed commit, 6 were refused there already, 1 is a control](pr2/final/review/A.md) | **PASS**. [29 tests: 22 fail on the reviewed commit, 6 were refused there already, 1 is a control](pr3/final/review/A.md) |
| **A5**, R11.5 | A conflict is on record for the same input under another name, or for another input | **PASS**. [24 tests: 22 fail on the reviewed commit, 2 are controls](pr2/final/review/A.md) | **PASS**. [24 tests: 22 fail on the reviewed commit, 2 are controls](pr3/final/review/A.md) |
| **A5a**, R11.5 | The chosen file gains its first independent run today, and another file about the same input has a conflict on record | **PASS**. [45 tests: 27 fail on the reviewed commit, 18 are controls](pr2/final/review/A5.md) | **PASS**. [45 tests: 27 fail on the reviewed commit, 18 are controls](pr3/final/review/A5.md) |
| **A5b**, R11.5 | Another file about the same input is not in order: a row says that it agrees next to another output, or no run can leave it behind, or the two files tell different stories | **PASS**. [46 tests: 38 fail on the reviewed commit, 8 are controls](pr2/final/review/A5.md) | **PASS**. [46 tests: 38 fail on the reviewed commit, 8 are controls](pr3/final/review/A5.md) |
| **A6**, R11.5 | The judge of the benchmark gets such a copy, with outer digests that fit, and the intact witness | not here | **PASS**. [5 tests: 2 fail on the reviewed commit, 2 were refused there already, 1 is a control](pr3/final/review/A6.md) |
| **B1**, R12.D | The saved answer about a run that was out of time says that it is a proof | not here | **PASS**. [10 tests: 8 fail on the reviewed commit, 2 were refused there already](pr3/final/review/B.md) |
| **B2**, R12.D | The saved answer about a proof claims more, or counts more obligations | not here | **PASS**. [15 tests: 4 fail on the reviewed commit, 3 were refused there already, 8 passed before, too](pr3/final/review/B.md) |
| **B3**, R12.D | The saved answer covers up a check that failed, or two runs swap their answers | not here | **PASS**. [20 tests: 12 fail on the reviewed commit, 8 were refused there already](pr3/final/review/B.md) |
| **B4**, R12.D | The answer changes together with every copy of it and every digest beside it | not here | **PASS**. [13 tests: 11 fail on the reviewed commit, 2 were refused there already](pr3/final/review/B.md) |
| **B5**, R12.D | Nothing, or the packed file is gone or changed, or the rules are others | not here | **PASS**. [10 tests: 2 are controls, 8 passed before, too](pr3/final/review/B.md) |
| **C1**, R12.C | The only run of a comparison was cut off, before and after that is on record | not here | **PASS**. [2 tests: 2 fail on the reviewed commit](pr3/final/review/C.md) |
| **C2**, R12.C | One comparison has one or two proofs, and the other one only a lost run | not here | **PASS**. [2 tests: 2 fail on the reviewed commit](pr3/final/review/C.md) |
| **C3**, R12.E | A good run comes after a lost one | not here | **PASS**. [1 test: 1 fails on the reviewed commit](pr3/final/review/C.md) |
| **C4**, R12.E | The only run was out of time, and is fully on record | not here | **PASS**. [1 test: 1 is a control](pr3/final/review/C.md) |
| **C5**, R12.C | A published packed file is gone or damaged, and another run is in order | not here | **PASS**. [4 tests: 4 were refused there already](pr3/final/review/C.md) |
| **C6**, R12.C | Nothing, or a series asks for no comparison, or for more than it has | not here | **PASS**. [3 tests: 2 were refused there already, 1 is a control](pr3/final/review/C.md) |

The page about [every finding of the reviews](https://github.com/windtf/invexalign/blob/74a7285ac60d8b511af069b956f00ddb17b7229d02fce686f31b1cf753b53e69/docs/review.md) says in words what was wrong and what holds now.

**Your own programs.** Both ran unchanged on the reviewed commits before anything was repaired, and ended with status 1 there: `check_sibling_replay.py` [about PR 2](reviewed/script-on-f344b72e.txt), and `check_saved_evidence.py` [about PR 2](reviewed/script-on-15078a08.txt) and [about PR 3](reviewed/script-on-b56f3b99.txt). They are also tests of the project now, byte for byte, and steps of each clean run.

## The runs of the comparisons

Each run was judged again from its packed file alone, by the repaired rules, in new processes. One checker has no installed package and needs only Python and the solver. The other one lifts both programs again, and runs the input of a difference on both. *Run by* is the version that made the evidence, and *checked by* the one that judged it now.

*Expected* is every run that was ever started under a name, whatever came out. `m3`, `m3b`, `m3c` and `m3d` belong to earlier versions of the tool. None of their files has changed, and every one of their runs holds, but none counts for the present version. `m3e` asked the same two questions with the version that has the follow-up, too, and counts. [attempts.md](attempts.md) has a line for each run.

| Series | Run by | Checked by | Expected | Recovered | Checked | Rejected | Unavailable | Newly run | Proofs that hold | Differences that hold |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [`m3`](attempts.md#m3) | [`d9bf3bb2`](https://github.com/windtf/invexalign/commit/d9bf3bb2a9774b131bbaf7a3ab9b32cfae92e5dd0ec7e5c95740746f7d726a43) | [`fbd87a01`](https://github.com/windtf/invexalign/commit/fbd87a0125e7e8bcb513c1de6472700066e57c9b8b42a0940d5dc3dcf97dc88b) | 2 | 2 | 2 | 0 | 0 | 0 | 1 | 1 |
| [`m3b`](attempts.md#m3b) | [`e786493f`](https://github.com/windtf/invexalign/commit/e786493ff5f255232ca8b5c1b918ba13b652a2ee0d2b754f8faa142a81c13ba1) | [`fbd87a01`](https://github.com/windtf/invexalign/commit/fbd87a0125e7e8bcb513c1de6472700066e57c9b8b42a0940d5dc3dcf97dc88b) | 2 | 2 | 2 | 0 | 0 | 0 | 1 | 1 |
| [`m3c`](attempts.md#m3c) | [`f67422f6`](https://github.com/windtf/invexalign/commit/f67422f6f1df76116e04e36c31c3da32b2d98096b0cf7764cf47207f5d96b2a9) | [`fbd87a01`](https://github.com/windtf/invexalign/commit/fbd87a0125e7e8bcb513c1de6472700066e57c9b8b42a0940d5dc3dcf97dc88b) | 2 | 2 | 2 | 0 | 0 | 0 | 1 | 1 |
| [`m3d`](attempts.md#m3d) | [`d4869922`](https://github.com/windtf/invexalign/commit/d4869922e8029fcd82222f06638b9e46ea2e6380649a2a8802aba296717c9fca) | [`fbd87a01`](https://github.com/windtf/invexalign/commit/fbd87a0125e7e8bcb513c1de6472700066e57c9b8b42a0940d5dc3dcf97dc88b) | 2 | 2 | 2 | 0 | 0 | 0 | 1 | 1 |
| [`m3e`](attempts.md#m3e) | [`2acc7b68`](https://github.com/windtf/invexalign/commit/2acc7b68ef07b6ad82df315ce9958eaeeec636e4ac3462c1ee3d4d3ab6b25c8c) | [`fbd87a01`](https://github.com/windtf/invexalign/commit/fbd87a0125e7e8bcb513c1de6472700066e57c9b8b42a0940d5dc3dcf97dc88b) | 2 | 2 | 2 | 0 | 0 | 2 | 1 | 1 |

## How to repeat it

From a clean checkout of a commit above, on Ubuntu 24.04 with `clang-18`, `lld-18`, `llvm-18` and `qemu-user`:

| Command | What it does |
| --- | --- |
| `make setup` | installs the pinned packages and Bitwuzla into the checkout |
| `python3 -BS tests/witness/check_sibling_replay.py` | your program of the follow-up |
| `python3 -BS tests/witness/check_saved_evidence.py --replay-only` | your program of the third review for PR 2. Without the option it is the one for PR 3 |
| `make review FINDING="A A5"` | the tests for a finding, on the commit that you reviewed and on this one. The same for `A6`, `B` and `C`, from PR 3 on. It needs the history of the branch |
| `make parity-recheck SERIES=m3c` | in PR 3: every published run of a series, judged again from its packed file. Without `SERIES` it takes all of them |
| `make parity-case CASE=s000-gcc` and `make parity-case CASE=s000-gcc VARIANT=wrong-lane` | in PR 3: a new run of the proof, and of the difference. In a checkout that has the runs already, the first one needs `python3 parity/candidate.py run s000-gcc --again` instead, because a second one needs a reason |
| `make test` | all tests |

[runner/sibling_commands.sh](runner/sibling_commands.sh) builds the two histories of the follow-up and four controls from genuine witnesses, and runs both replay commands on every file, with the old code and with the new. [runner/five_commands.sh](runner/five_commands.sh) runs the five commands of finding A, on a real witness, on five changed copies and on a restored one. [runner/clean_run.py](runner/clean_run.py) makes a run like the ones here: a new container for each job, a fresh clone from GitHub, and then the steps of the workflow file of that commit.

