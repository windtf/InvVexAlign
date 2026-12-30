# The third review and its follow-up: saved evidence

This page answers *InvVexAlign-PR2-A5-Follow-up.md* and the review before it, *InvVexAlign-PR-Review-3-Saved-Evidence.md*. The follow-up is about PR 2, and [the page about PR 2](pr2/README.md) has all of its logs: your program on the old commit and on the new one, [every replay command on both](pr2/replays.md), and the whole workflow on exactly that commit.

A program made this page from the logs and records on this branch and in the pull requests ([how](runner/handoff.py)), and it stops if a decision does not follow from them. [handoff.json](handoff.json) has the same for another program: one row for every test and every parameter, with the commits, the change, what stayed as it was, the commands, both exit statuses, both decisions, the control, and the place of the raw evidence.

This branch holds logs and nothing else, and shares no history with the code.

## Decisions

| Finding | PR 2 | PR 3 |
| --- | --- | --- |
| **A**, a saved output contradicts its own witness | **PASS**. | **OPEN**. The repair is carried over, and its logs follow, with A6 |
| **A5**, follow-up: another file about the same input is forgotten when one file is replayed | **PASS**. | **OPEN**. The repair is carried over, and its logs follow |
| **B**, a cached verdict can suppress a real run | It has no benchmark accounting | **OPEN**. The logs follow |
| **C**, a lost launch passes a full check | It has no benchmark accounting | **OPEN**. The logs follow |

| Pull request | Commit that you reviewed | Commit now | Its base now | Logs of the whole workflow |
| --- | --- | --- | --- | --- |
| [PR 2](https://github.com/windtf/invexalign/pull/2), the foundations | `15078a081df42a4841ec1b334b2ec5ac5a62b245f91c2490aa5c47d0dbb4cf42`, then `f344b72e355efe40bcfa344b7e31e4028cb013fae02e6605628310b34cfae70f` | `372fc8d4c0c8bde56ce0efbbb5a63ccd33fe5067969d9546cb3536e1e3a0c802` | `815e4b4c47e70568e1c6949d9fc1fd23f56e01d12900d63223fd19750ce7ce0d`, `main` with PR 1 | [all steps](pr2/README.md) |
| [PR 3](https://github.com/windtf/invexalign/pull/3), the verifier | `b56f3b99bc4f0a81fb7b9b7f3a41976812b4a25efbd2852aac7a6899ccc97da5` | not proposed yet | not proposed yet | It comes back after PR 2 |

## The groups of tests

*Fail on the reviewed commit* means that the same test ran there and noticed the defect. A *control* has to pass on both commits. It shows that the others do not fail because something is broken. Each link leads to a page with a line for every parameter. The reviewed commit of A5a and A5b is `f344b72e`. For the others it is the first one in the table above.

| Group | What changes | PR 2 | PR 3 |
| --- | --- | --- | --- |
| **A1**, R11.5 | Nothing. The five commands meet the witness as `verify --native` wrote it | **PASS**. [1 test: 1 is a control](pr2/final/review/A.md) | **OPEN** |
| **A2**, R11.5 | One bit of a saved return value, of the processor or of Unicorn, on the left or on the right, with the good row before or after it | **PASS**. [8 tests: 8 fail on the reviewed commit](pr2/final/review/A.md) | **OPEN** |
| **A3**, R11.5 | One byte of the buffer in a row that agrees, the whole output of a row, or one field of it | **PASS**. [18 tests: 16 fail on the reviewed commit, 2 were refused there already](pr2/final/review/A.md) | **OPEN** |
| **A4**, R11.5 | The lifted code is called independent, a row says what no run can leave behind, or an engine was really skipped | **PASS**. [29 tests: 22 fail on the reviewed commit, 6 were refused there already, 1 is a control](pr2/final/review/A.md) | **OPEN** |
| **A5**, R11.5 | A conflict is on record for the same input under another name, or for another input | **PASS**. [24 tests: 22 fail on the reviewed commit, 2 are controls](pr2/final/review/A.md) | **OPEN** |
| **A5a**, R11.5 | The chosen file gains its first independent run today, and another file about the same input has a conflict on record | **PASS**. [45 tests: 27 fail on the reviewed commit, 18 are controls](pr2/final/review/A5.md) | **OPEN** |
| **A5b**, R11.5 | Another file about the same input is not in order: a row says that it agrees next to another output, or no run can leave it behind, or the two files tell different stories | **PASS**. [46 tests: 38 fail on the reviewed commit, 8 are controls](pr2/final/review/A5.md) | **OPEN** |
| **A6**, R11.5 | The judge of the benchmark gets such a copy, with outer digests that fit, and the intact witness | not here | **OPEN** |
| **B1**, R12.D | The saved answer about a run that was out of time says that it is a proof | not here | **OPEN** |
| **B2**, R12.D | The saved answer about a proof claims more, or counts more obligations | not here | **OPEN** |
| **B3**, R12.D | The saved answer covers up a check that failed, or two runs swap their answers | not here | **OPEN** |
| **B4**, R12.D | The answer changes together with every copy of it and every digest beside it | not here | **OPEN** |
| **B5**, R12.D | Nothing, or the packed file is gone or changed, or the rules are others | not here | **OPEN** |
| **C1**, R12.C | The only run of a comparison was cut off, before and after that is on record | not here | **OPEN** |
| **C2**, R12.C | One comparison has one or two proofs, and the other one only a lost run | not here | **OPEN** |
| **C3**, R12.E | A good run comes after a lost one | not here | **OPEN** |
| **C4**, R12.E | The only run was out of time, and is fully on record | not here | **OPEN** |
| **C5**, R12.C | A published packed file is gone or damaged, and another run is in order | not here | **OPEN** |
| **C6**, R12.C | Nothing, or a series asks for no comparison, or for more than it has | not here | **OPEN** |

The page about [every finding of the reviews](https://github.com/windtf/invexalign/blob/372fc8d4c0c8bde56ce0efbbb5a63ccd33fe5067969d9546cb3536e1e3a0c802/docs/review.md) says in words what was wrong and what holds now.

**Your own programs.** Both ran unchanged on the reviewed commits before anything was repaired, and ended with status 1 there: `check_sibling_replay.py` [about PR 2](reviewed/script-on-f344b72e.txt), and `check_saved_evidence.py` [about PR 2](reviewed/script-on-15078a08.txt) and [about PR 3](reviewed/script-on-b56f3b99.txt). They are also tests of the project now, byte for byte, and steps of each clean run.

## How to repeat it

From a clean checkout of a commit above, on Ubuntu 24.04 with `clang-18`, `lld-18`, `llvm-18` and `qemu-user`:

| Command | What it does |
| --- | --- |
| `make setup` | installs the pinned packages and Bitwuzla into the checkout |
| `python3 -BS tests/witness/check_sibling_replay.py` | your program of the follow-up |
| `python3 -BS tests/witness/check_saved_evidence.py --replay-only` | your program of the third review for PR 2. Without the option it is the one for PR 3 |
| `make review FINDING="A A5"` | the tests for a finding, on the commit that you reviewed and on this one. It needs the history of the branch |
| `make test` | all tests |

[runner/sibling_commands.sh](runner/sibling_commands.sh) builds the two histories of the follow-up and four controls from genuine witnesses, and runs both replay commands on every file, with the old code and with the new. [runner/five_commands.sh](runner/five_commands.sh) runs the five commands of finding A, on a real witness, on five changed copies and on a restored one. [runner/clean_run.py](runner/clean_run.py) makes a run like the ones here: a new container for each job, a fresh clone from GitHub, and then the steps of the workflow file of that commit.

