# The third review: saved evidence

This page answers *InvVexAlign-PR-Review-3-Saved-Evidence.md*. A program made it from the logs and records on this branch and in the pull requests ([how](runner/handoff.py)), and it stops if a decision does not follow from them. [handoff.json](handoff.json) has the same for another program: one row for every test and every parameter, with the commits, the change, what stayed as it was, the commands, both exit statuses, both decisions, the control, and the place of the raw evidence.

This branch holds logs and nothing else, and shares no history with the code.

## Decisions

| Finding | PR 2 | PR 3 |
| --- | --- | --- |
| **A**, a saved output contradicts its own witness | **PASS**. | **OPEN**. The repair is carried over, and its logs follow, with A6 |
| **B**, a cached verdict can suppress a real run | It has no benchmark accounting | **OPEN**. The logs follow |
| **C**, a lost launch passes a full check | It has no benchmark accounting | **OPEN**. The logs follow |

| Pull request | Commit that you reviewed | Commit now | Its base now | Logs of the whole workflow |
| --- | --- | --- | --- | --- |
| [PR 2](https://github.com/windtf/invexalign/pull/2), the foundations | `15078a081df42a4841ec1b334b2ec5ac5a62b245f91c2490aa5c47d0dbb4cf42` | `f344b72e355efe40bcfa344b7e31e4028cb013fae02e6605628310b34cfae70f` | `815e4b4c47e70568e1c6949d9fc1fd23f56e01d12900d63223fd19750ce7ce0d`, `main` with PR 1 | [all steps](pr2/README.md) |
| [PR 3](https://github.com/windtf/invexalign/pull/3), the verifier | `b56f3b99bc4f0a81fb7b9b7f3a41976812b4a25efbd2852aac7a6899ccc97da5` |  |  | It comes back after PR 2 |

## The seventeen groups of tests

*Fail on the reviewed commit* means that the same test ran there and noticed the defect. A *control* has to pass on both commits. It shows that the others do not fail because something is broken. Each link leads to a page with a line for every parameter.

| Group | What changes | PR 2 | PR 3 |
| --- | --- | --- | --- |
| **A1**, R11.5 | Nothing. The five commands meet the witness as `verify --native` wrote it | **PASS**. [1 test: 1 is a control](pr2/final/review/A.md) | **OPEN** |
| **A2**, R11.5 | One bit of a saved return value, of the processor or of Unicorn, on the left or on the right, with the good row before or after it | **PASS**. [8 tests: 8 fail on the reviewed commit](pr2/final/review/A.md) | **OPEN** |
| **A3**, R11.5 | One byte of the buffer in a row that agrees, the whole output of a row, or one field of it | **PASS**. [18 tests: 16 fail on the reviewed commit, 2 were refused there already](pr2/final/review/A.md) | **OPEN** |
| **A4**, R11.5 | The lifted code is called independent, a row says what no run can leave behind, or an engine was really skipped | **PASS**. [29 tests: 22 fail on the reviewed commit, 6 were refused there already, 1 is a control](pr2/final/review/A.md) | **OPEN** |
| **A5**, R11.5 | A conflict is on record for the same input under another name, or for another input | **PASS**. [24 tests: 22 fail on the reviewed commit, 2 are controls](pr2/final/review/A.md) | **OPEN** |
| **A6**, R11.5 | The judge of the benchmark gets such a copy, with outer digests that fit, and the intact witness |  | **OPEN** |
| **B1**, R12.D | The saved answer about a run that was out of time says that it is a proof |  | **OPEN** |
| **B2**, R12.D | The saved answer about a proof claims more, or counts more obligations |  | **OPEN** |
| **B3**, R12.D | The saved answer covers up a check that failed, or two runs swap their answers |  | **OPEN** |
| **B4**, R12.D | The answer changes together with every copy of it and every digest beside it |  | **OPEN** |
| **B5**, R12.D | Nothing, or the packed file is gone or changed, or the rules are others |  | **OPEN** |
| **C1**, R12.C | The only run of a comparison was cut off, before and after that is on record |  | **OPEN** |
| **C2**, R12.C | One comparison has one or two proofs, and the other one only a lost run |  | **OPEN** |
| **C3**, R12.E | A good run comes after a lost one |  | **OPEN** |
| **C4**, R12.E | The only run was out of time, and is fully on record |  | **OPEN** |
| **C5**, R12.C | A published packed file is gone or damaged, and another run is in order |  | **OPEN** |
| **C6**, R12.C | Nothing, or a series asks for no comparison, or for more than it has |  | **OPEN** |

The page about [every finding of the reviews](https://github.com/windtf/invexalign/blob/f344b72e355efe40bcfa344b7e31e4028cb013fae02e6605628310b34cfae70f/docs/review.md) says in words what was wrong and what holds now.

**Your own program.** `check_saved_evidence.py` ran unchanged on both reviewed commits before anything was repaired, and ended with status 1 there: [its answer about PR 2](reviewed/script-on-15078a08.txt), and [about PR 3](reviewed/script-on-b56f3b99.txt). It is also a test of the project now, byte for byte, and a step of each clean run.

## How to repeat it

From a clean checkout of a commit above, on Ubuntu 24.04 with `clang-18`, `lld-18`, `llvm-18` and `qemu-user`:

| Command | What it does |
| --- | --- |
| `make setup` | installs the pinned packages and Bitwuzla into the checkout |
| `python3 -BS tests/witness/check_saved_evidence.py --replay-only` | your program for PR 2. Without the option it is the one for PR 3 |
| `make review FINDING=A` | the tests for a finding, on the commit that you reviewed and on this one. It needs the history of the branch |
| `make test` | all tests |

[runner/five_commands.sh](runner/five_commands.sh) runs the five commands of finding A, on a real witness, on five changed copies and on a restored one. [runner/clean_run.py](runner/clean_run.py) makes a run like the ones here: a new container for each job, a fresh clone from GitHub, and then the steps of the workflow file of that commit.

