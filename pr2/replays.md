# The replay commands, on the old commit and on the new one

*Old* is `f344b72e355efe40bcfa344b7e31e4028cb013fae02e6605628310b34cfae70f`, the commit that was reviewed. *New* is `372fc8d4c0c8bde56ce0efbbb5a63ccd33fe5067969d9546cb3536e1e3a0c802`. Both read the same 6 bundles, and each file of them with both commands. That makes 24 commands on each commit.
4 of them end in another way on the old commit than the review requires, and none on the new one.

Each table has the exit status and the reason that the command gives. [The log](final/logs/follow-up/05-the-replay-commands-of-the-follow-up-on-both-commits.log) has all that it prints, and before that the digests of both starts, of the manifest and of both files. After the commands it compares the digests again.

## A5a

- `counterexample.json`: test training-1-0-random, P = 0x50d503df48a0, and word 46b5b68b, confirmed False. The rows say lifted left agrees 0x8bb6b546; unicorn left agrees 0x8bb6b546; native left disagrees 0x8bb6b547; lifted right agrees 0x8bb6b547; unicorn right agrees 0x8bb6b547; native right agrees 0x8bb6b547
- `unconfirmed-1.json`: test another-name, P = 0x50d503df48a0, and word 46b5b68b, confirmed False. The rows say lifted left agrees 0x8bb6b546; unicorn left skipped; native left skipped; lifted right agrees 0x8bb6b547; unicorn right skipped; native right skipped
- Do both files start both functions in the same state? Yes. Files that the manifest does not describe: none

| Command | Required | Old | New |
| --- | --- | --- | --- |
| `aligncheck replay "$BUNDLE/counterexample.json"` | 2 | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but when this was recorded, the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but when this was recorded, the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here |
| `aligncheck replay "$BUNDLE/counterexample.json" --native` | 2 | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but when this was recorded, the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but when this was recorded, the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here |
| `aligncheck replay "$BUNDLE/unconfirmed-1.json"` | 2 | **0**. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but counterexample.json is about the same input, and there the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here |
| `aligncheck replay "$BUNDLE/unconfirmed-1.json" --native` | 2 | **0**. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but counterexample.json is about the same input, and there the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here |

## A5a, control: another input

- `counterexample.json`: test training-1-0-random, P = 0x50d503df48a0, and word 46b5b68b, confirmed False. The rows say lifted left agrees 0x8bb6b546; unicorn left agrees 0x8bb6b546; native left disagrees 0x8bb6b547; lifted right agrees 0x8bb6b547; unicorn right agrees 0x8bb6b547; native right agrees 0x8bb6b547
- `unconfirmed-1.json`: test another-name, P = 0x3cac22c36290, and word 00000000, confirmed False. The rows say lifted left agrees 0x0; unicorn left skipped; native left skipped; lifted right agrees 0x1; unicorn right skipped; native right skipped
- Do both files start both functions in the same state? No. Files that the manifest does not describe: none

| Command | Required | Old | New |
| --- | --- | --- | --- |
| `aligncheck replay "$BUNDLE/counterexample.json"` | 2 | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but when this was recorded, the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but when this was recorded, the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here |
| `aligncheck replay "$BUNDLE/counterexample.json" --native` | 2 | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but when this was recorded, the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but when this was recorded, the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here |
| `aligncheck replay "$BUNDLE/unconfirmed-1.json"` | 0 | 0. reproduced: return value is 0x0 on the left and 0x1 on the right | 0. reproduced: return value is 0x0 on the left and 0x1 on the right |
| `aligncheck replay "$BUNDLE/unconfirmed-1.json" --native` | 0 | 0. reproduced: return value is 0x0 on the left and 0x1 on the right | 0. reproduced: return value is 0x0 on the left and 0x1 on the right |

## A5b, control: the bit as it was

- `counterexample.json`: test training-1-0-random, P = 0x50d503df48a0, and word 46b5b68b, confirmed True. The rows say lifted left agrees 0x8bb6b546; unicorn left agrees 0x8bb6b546; native left agrees 0x8bb6b546; lifted right agrees 0x8bb6b547; unicorn right agrees 0x8bb6b547; native right agrees 0x8bb6b547
- `unconfirmed-1.json`: test another-name, P = 0x50d503df48a0, and word 46b5b68b, confirmed False. The rows say lifted left agrees 0x8bb6b546; unicorn left agrees 0x8bb6b546; native left agrees 0x8bb6b546; lifted right agrees 0x8bb6b547; unicorn right skipped; native right skipped
- Do both files start both functions in the same state? Yes. Files that the manifest does not describe: none

| Command | Required | Old | New |
| --- | --- | --- | --- |
| `aligncheck replay "$BUNDLE/counterexample.json"` | 0 | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right |
| `aligncheck replay "$BUNDLE/counterexample.json" --native` | 0 | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right |
| `aligncheck replay "$BUNDLE/unconfirmed-1.json"` | 0 | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right |
| `aligncheck replay "$BUNDLE/unconfirmed-1.json" --native` | 0 | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right |

## A5b

- `counterexample.json`: test training-1-0-random, P = 0x50d503df48a0, and word 46b5b68b, confirmed True. The rows say lifted left agrees 0x8bb6b546; unicorn left agrees 0x8bb6b546; native left agrees 0x8bb6b546; lifted right agrees 0x8bb6b547; unicorn right agrees 0x8bb6b547; native right agrees 0x8bb6b547
- `unconfirmed-1.json`: test another-name, P = 0x50d503df48a0, and word 46b5b68b, confirmed False. The rows say lifted left agrees 0x8bb6b546; unicorn left agrees 0x8bb6b546; native left agrees 0x8bb6b547; lifted right agrees 0x8bb6b547; unicorn right skipped; native right skipped
- Do both files start both functions in the same state? Yes. Files that the manifest does not describe: none

| Command | Required | Old | New |
| --- | --- | --- | --- |
| `aligncheck replay "$BUNDLE/counterexample.json"` | 1 | **0**. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right | 1. REJECTED: unconfirmed-1.json is about the same input, and something is wrong there: the record of native about the left function says that it agrees, but return value is 0x8bb6b547 in its output, and 0x8bb6b546 in the output of the function |
| `aligncheck replay "$BUNDLE/counterexample.json" --native` | 1 | **0**. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right | 1. REJECTED: unconfirmed-1.json is about the same input, and something is wrong there: the record of native about the left function says that it agrees, but return value is 0x8bb6b547 in its output, and 0x8bb6b546 in the output of the function |
| `aligncheck replay "$BUNDLE/unconfirmed-1.json"` | 1 | 1. REJECTED: the record of native about the left function says that it agrees, but return value is 0x8bb6b547 in its output, and 0x8bb6b546 in the output of the function | 1. REJECTED: the record of native about the left function says that it agrees, but return value is 0x8bb6b547 in its output, and 0x8bb6b546 in the output of the function |
| `aligncheck replay "$BUNDLE/unconfirmed-1.json" --native` | 1 | 1. REJECTED: the record of native about the left function says that it agrees, but return value is 0x8bb6b547 in its output, and 0x8bb6b546 in the output of the function; the run of the left function on native has another entry for 'output' than was recorded | 1. REJECTED: the record of native about the left function says that it agrees, but return value is 0x8bb6b547 in its output, and 0x8bb6b546 in the output of the function; the run of the left function on native has another entry for 'output' than was recorded |

## control: a conflict next to a claim on record

- `counterexample.json`: test training-1-0-random, P = 0x50d503df48a0, and word 46b5b68b, confirmed True. The rows say lifted left agrees 0x8bb6b546; unicorn left agrees 0x8bb6b546; native left agrees 0x8bb6b546; lifted right agrees 0x8bb6b547; unicorn right agrees 0x8bb6b547; native right agrees 0x8bb6b547
- `unconfirmed-1.json`: test another-name, P = 0x50d503df48a0, and word 46b5b68b, confirmed False. The rows say lifted left agrees 0x8bb6b546; unicorn left agrees 0x8bb6b546; native left disagrees 0x8bb6b547; lifted right agrees 0x8bb6b547; unicorn right agrees 0x8bb6b547; native right agrees 0x8bb6b547
- Do both files start both functions in the same state? Yes. Files that the manifest does not describe: none

| Command | Required | Old | New |
| --- | --- | --- | --- |
| `aligncheck replay "$BUNDLE/counterexample.json"` | 1 | 1. REJECTED: it calls the difference confirmed, but unconfirmed-1.json is about the same input, and there the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here | 1. REJECTED: it calls the difference confirmed, but unconfirmed-1.json is about the same input, and there the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here |
| `aligncheck replay "$BUNDLE/counterexample.json" --native` | 1 | 1. REJECTED: it calls the difference confirmed, but unconfirmed-1.json is about the same input, and there the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here | 1. REJECTED: it calls the difference confirmed, but unconfirmed-1.json is about the same input, and there the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here |
| `aligncheck replay "$BUNDLE/unconfirmed-1.json"` | 2 | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but when this was recorded, the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but when this was recorded, the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here |
| `aligncheck replay "$BUNDLE/unconfirmed-1.json" --native` | 2 | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but when this was recorded, the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here | 2. not confirmed: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right when lifted, but when this was recorded, the lifted code and native disagree about the left function: the return value is 0x8bb6b546 when lifted and 0x8bb6b547 here |

## control: every engine was skipped in the other file

- `counterexample.json`: test training-1-0-random, P = 0x50d503df48a0, and word 46b5b68b, confirmed True. The rows say lifted left agrees 0x8bb6b546; unicorn left agrees 0x8bb6b546; native left agrees 0x8bb6b546; lifted right agrees 0x8bb6b547; unicorn right agrees 0x8bb6b547; native right agrees 0x8bb6b547
- `unconfirmed-1.json`: test another-name, P = 0x50d503df48a0, and word 46b5b68b, confirmed False. The rows say lifted left agrees 0x8bb6b546; unicorn left skipped; native left skipped; lifted right agrees 0x8bb6b547; unicorn right skipped; native right skipped
- Do both files start both functions in the same state? Yes. Files that the manifest does not describe: none

| Command | Required | Old | New |
| --- | --- | --- | --- |
| `aligncheck replay "$BUNDLE/counterexample.json"` | 0 | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right |
| `aligncheck replay "$BUNDLE/counterexample.json" --native` | 0 | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right |
| `aligncheck replay "$BUNDLE/unconfirmed-1.json"` | 0 | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right |
| `aligncheck replay "$BUNDLE/unconfirmed-1.json" --native` | 0 | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right | 0. reproduced: return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right |
