# Every attempt, and what it is worth today

Each run was checked twice more, in new processes, from its packed file alone. The first check has no installed package and needs only Python and the solver. The second one lifts both programs again and runs the input of a difference on both. *Counted then* is what the report of that day said. *Today* is what the rules of the repaired version say.

The packed files are in Git. [handoff.json](handoff.json) has the command that brings each one, and its SHA-256.

## m3

2 attempts, run by [`d9bf3bb2`](https://github.com/windtf/invexalign/commit/d9bf3bb2a9774b131bbaf7a3ab9b32cfae92e5dd0ec7e5c95740746f7d726a43). Checked again by [`21b1531d`](https://github.com/windtf/invexalign/commit/21b1531d4a3d8798a49d3d8333662f42a890b4a904471276ab0a4c8aa67d83cb) with the rules `9631b40aecc7`.

- `parity/series/m3.json`: SHA-256 `d6c38386548f9c5d14a42c1f0592138787b22cc354b93383b37505c44b96efe1`
- `parity/attempts/candidate/m3.json`: SHA-256 `8c125c9777a5f017930b6a5b281456b3dfffbea0edd58b2f95fb8958be2bb7eb`

| Attempt | It said | Check without packages | Check from the programs | Graph | Obligations that hold | Independent runs | Counted then | Today |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `20261229T105418Z-s000-gcc-wrong-lane-m3` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees |  | holds. the series m3 belongs to an earlier version of the tool |
| `20261229T105428Z-s000-gcc-m3` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  |  | holds. the series m3 belongs to an earlier version of the tool |

## m3b

2 attempts, run by [`e786493f`](https://github.com/windtf/invexalign/commit/e786493ff5f255232ca8b5c1b918ba13b652a2ee0d2b754f8faa142a81c13ba1). Checked again by [`21b1531d`](https://github.com/windtf/invexalign/commit/21b1531d4a3d8798a49d3d8333662f42a890b4a904471276ab0a4c8aa67d83cb) with the rules `9631b40aecc7`.

- `parity/series/m3b.json`: SHA-256 `6d4c0fdec69996692e5af825bfaaaa3935f53e36873b24afbc9bb02c76c5ab51`
- `parity/attempts/candidate/m3b.json`: SHA-256 `7706e834c7ac41575964e3861584f242d83bf11d30e6eff31eae649d36c9e7a3`

| Attempt | It said | Check without packages | Check from the programs | Graph | Obligations that hold | Independent runs | Counted then | Today |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `20261229T123341Z-s000-gcc-wrong-lane-m3b` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees | yes | holds. the series m3b belongs to an earlier version of the tool |
| `20261229T123357Z-s000-gcc-m3b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  | yes | holds. the series m3b belongs to an earlier version of the tool |

## m3c

2 attempts, run by [`f67422f6`](https://github.com/windtf/invexalign/commit/f67422f6f1df76116e04e36c31c3da32b2d98096b0cf7764cf47207f5d96b2a9). Checked again by [`21b1531d`](https://github.com/windtf/invexalign/commit/21b1531d4a3d8798a49d3d8333662f42a890b4a904471276ab0a4c8aa67d83cb) with the rules `9631b40aecc7`.

- `parity/series/m3c.json`: SHA-256 `3dbdc3fb07f1e76a777e22cf5c1f4d00c7d4e18e2fc510730cac00c01725d3d9`
- `parity/attempts/candidate/m3c.json`: SHA-256 `d0b7ea6a56498756c316cbd54b37b747f428a786cb426f36ac4bfd4cb44b5936`

| Attempt | It said | Check without packages | Check from the programs | Graph | Obligations that hold | Independent runs | Counted then | Today |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `20261229T211708Z-s000-gcc-m3c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  |  | counts |
| `20261229T211723Z-s000-gcc-wrong-lane-m3c` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees |  | counts |

## m4

64 attempts, run by [`80d92fc9`](https://github.com/windtf/invexalign/commit/80d92fc96523447e68bb5c34b186ce75f503a71429245c6042f60eb30c65a673). Checked again by [`f0c6650c`](https://github.com/windtf/invexalign/commit/f0c6650ce392c2ddea46995f3e5202a2bd7603dd280dbc79646a85a1889933b7) with the rules `8a503105175d`.

- `parity/series/m4.json`: SHA-256 `1fc795b7074829d793c85ef4d773c9b99dfbcff40aacfb37029fcd0400f56a5e`
- `parity/attempts/candidate/m4.json`: SHA-256 `67624afba7a02215a1eff90d69faf0d742793b0a52d82bed22b23f895b264e7c`

| Attempt | It said | Check without packages | Check from the programs | Graph | Obligations that hold | Independent runs | Counted then | Today |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `20261229T145727Z-s000-gcc-wrong-lane-m4` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T145737Z-s000-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T145749Z-paper_example-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 6 edges | equivalence 74 of 74, safety 32 of 32, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T145825Z-strlen-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 17 edges | equivalence 235 of 235, safety 22 of 49, termination 0 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T145839Z-aplas17-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 6 edges | equivalence 103 of 103, safety 45 of 45, termination 4 of 4 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T145904Z-s000-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 77 of 77, safety 32 of 32, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T145915Z-s1112-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T145927Z-s1112-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 75 of 75, safety 32 of 32, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T145938Z-s112-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 74 of 74, safety 45 of 45, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T145953Z-s112-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 49 of 49, safety 18 of 18, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150012Z-s121-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 68 of 68, safety 45 of 45, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150025Z-s121-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 7 edges | equivalence 102 of 102, safety 56 of 56, termination 4 of 4 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150038Z-s1221-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 64 of 64, safety 27 of 27, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150049Z-s1221-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 68 of 68, safety 27 of 27, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150100Z-s122-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 99 of 99, safety 51 of 51, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150115Z-s122-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 51 of 51, safety 12 of 18, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150132Z-s1251-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 59 of 59, safety 47 of 47, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150147Z-s1251-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 72 of 72, safety 47 of 47, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150206Z-s127-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 5 edges | equivalence 86 of 86, safety 120 of 120, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150221Z-s127-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 49 of 49, safety 24 of 24, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150237Z-s1281-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 67 of 67, safety 47 of 47, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150255Z-s1281-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 80 of 80, safety 47 of 47, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150313Z-s1351-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 55 of 55, safety 27 of 27, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150326Z-s1351-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 75 of 75, safety 42 of 42, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150341Z-s162-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 69 of 69, safety 56 of 56, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150353Z-s162-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 7 edges | equivalence 104 of 104, safety 68 of 68, termination 4 of 4 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150407Z-s173-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 7 edges | equivalence 96 of 96, safety 43 of 43, termination 4 of 4 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150418Z-s173-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 88 of 88, safety 33 of 33, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150430Z-s176-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 14 edges | equivalence 517 of 517, safety 147 of 147, termination 13 of 13 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150535Z-s176-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 5 edges | equivalence 85 of 85, safety 26 of 26, termination 5 of 5 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150608Z-s2244-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 70 of 70, safety 67 of 67, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150622Z-s2244-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 7 edges | equivalence 108 of 108, safety 80 of 80, termination 4 of 4 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150641Z-s243-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 49 of 49, safety 26 of 26, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150707Z-s243-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 74 of 74, safety 89 of 89, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150725Z-s251-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 32 of 32, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150739Z-s251-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 73 of 73, safety 52 of 52, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150752Z-s3251-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 91 of 91, safety 91 of 91, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150814Z-s3251-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 51 of 51, safety 26 of 26, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T150842Z-s351-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 2 nodes, 16 edges | equivalence 360 of 360, safety 786 of 786 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151217Z-s351-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 63 of 63, safety 35 of 35, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151228Z-s452-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 79 of 79, safety 27 of 27, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151242Z-s452-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 45 of 45, safety 18 of 18, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151303Z-s453-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 80 of 80, safety 22 of 22, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151315Z-s453-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 51 of 51, safety 16 of 16, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151334Z-sum1d-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 51 of 51, safety 9 of 9, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151344Z-sum1d-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 67 of 67, safety 14 of 14, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151354Z-vdotr-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 50 of 50, safety 14 of 14, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151404Z-vdotr-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 65 of 65, safety 24 of 24, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151414Z-vpvpv-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 32 of 32, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151426Z-vpvpv-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 73 of 73, safety 52 of 52, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151437Z-vpv-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 55 of 55, safety 27 of 27, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151447Z-vpv-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 71 of 71, safety 42 of 42, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151458Z-vpvts-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 69 of 69, safety 29 of 29, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151510Z-vpvts-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 79 of 79, safety 42 of 42, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151522Z-vpvtv-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 32 of 32, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151533Z-vpvtv-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 73 of 73, safety 52 of 52, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151545Z-vtv-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 55 of 55, safety 27 of 27, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151557Z-vtv-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 71 of 71, safety 42 of 42, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151607Z-vtvtv-gcc-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 32 of 32, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151618Z-vtvtv-llvm-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 73 of 73, safety 52 of 52, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151633Z-vdotr-gcc-sum-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 14 of 14, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151644Z-vdotr-gcc-wrong-sum-m4` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151649Z-vdotr-llvm-sum-m4` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 71 of 71, safety 24 of 24, termination 2 of 2 |  | yes | holds. the series m4 belongs to an earlier version of the tool |
| `20261229T151659Z-vdotr-llvm-wrong-sum-m4` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 10 of 10 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees | yes | holds. the series m4 belongs to an earlier version of the tool |

## m4b

64 attempts, run by [`470a692a`](https://github.com/windtf/invexalign/commit/470a692a261277855a5d837d73807ffdfcbed4a29e52b953c1889294c2cc421b). Checked again by [`f0c6650c`](https://github.com/windtf/invexalign/commit/f0c6650ce392c2ddea46995f3e5202a2bd7603dd280dbc79646a85a1889933b7) with the rules `8a503105175d`.

- `parity/series/m4b.json`: SHA-256 `266508d01cfc9eccc7a7e43815e1abdfcef38bafc585027c43f0d55397d42abc`
- `parity/attempts/candidate/m4b.json`: SHA-256 `7bb58eb41fd9ce066bd40e48f240f09641b6ea98e32086955b817adf5b25212a`

| Attempt | It said | Check without packages | Check from the programs | Graph | Obligations that hold | Independent runs | Counted then | Today |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `20261230T020328Z-paper_example-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 6 edges | equivalence 74 of 74, safety 32 of 32, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020356Z-strlen-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 17 edges | equivalence 235 of 235, safety 22 of 49, termination 0 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020412Z-aplas17-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 6 edges | equivalence 103 of 103, safety 45 of 45, termination 4 of 4 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020440Z-s000-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020451Z-s000-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 77 of 77, safety 32 of 32, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020502Z-s1112-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020514Z-s1112-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 75 of 75, safety 32 of 32, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020525Z-s112-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 74 of 74, safety 45 of 45, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020539Z-s112-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 49 of 49, safety 18 of 18, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020558Z-s121-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 68 of 68, safety 45 of 45, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020611Z-s121-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 7 edges | equivalence 102 of 102, safety 56 of 56, termination 4 of 4 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020625Z-s1221-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 64 of 64, safety 27 of 27, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020636Z-s1221-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 68 of 68, safety 27 of 27, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020648Z-s122-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 99 of 99, safety 51 of 51, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020703Z-s122-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 51 of 51, safety 12 of 18, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020720Z-s1251-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 59 of 59, safety 47 of 47, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020734Z-s1251-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 72 of 72, safety 47 of 47, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020749Z-s127-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 5 edges | equivalence 86 of 86, safety 120 of 120, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020802Z-s127-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 49 of 49, safety 24 of 24, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020815Z-s1281-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 67 of 67, safety 47 of 47, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020830Z-s1281-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 80 of 80, safety 47 of 47, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020847Z-s1351-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 55 of 55, safety 27 of 27, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020900Z-s1351-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 75 of 75, safety 42 of 42, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020912Z-s162-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 69 of 69, safety 56 of 56, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020925Z-s162-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 7 edges | equivalence 104 of 104, safety 68 of 68, termination 4 of 4 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020940Z-s173-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 7 edges | equivalence 96 of 96, safety 43 of 43, termination 4 of 4 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T020951Z-s173-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 88 of 88, safety 33 of 33, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021003Z-s176-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 14 edges | equivalence 517 of 517, safety 147 of 147, termination 13 of 13 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021102Z-s176-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 5 edges | equivalence 85 of 85, safety 26 of 26, termination 5 of 5 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021129Z-s2244-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 70 of 70, safety 67 of 67, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021142Z-s2244-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 7 edges | equivalence 108 of 108, safety 80 of 80, termination 4 of 4 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021157Z-s243-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 49 of 49, safety 26 of 26, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021219Z-s243-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 74 of 74, safety 89 of 89, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021235Z-s251-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 32 of 32, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021246Z-s251-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 73 of 73, safety 52 of 52, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021257Z-s3251-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 91 of 91, safety 91 of 91, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021317Z-s3251-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 51 of 51, safety 26 of 26, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021341Z-s351-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 2 nodes, 16 edges | equivalence 360 of 360, safety 786 of 786 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021706Z-s351-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 63 of 63, safety 35 of 35, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021717Z-s452-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 79 of 79, safety 27 of 27, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021732Z-s452-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 45 of 45, safety 18 of 18, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021754Z-s453-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 80 of 80, safety 22 of 22, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021807Z-s453-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 51 of 51, safety 16 of 16, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021826Z-sum1d-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 51 of 51, safety 9 of 9, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021836Z-sum1d-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 67 of 67, safety 14 of 14, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021846Z-vdotr-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 50 of 50, safety 14 of 14, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021856Z-vdotr-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 65 of 65, safety 24 of 24, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021906Z-vpvpv-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 32 of 32, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021917Z-vpvpv-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 73 of 73, safety 52 of 52, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021928Z-vpv-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 55 of 55, safety 27 of 27, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021939Z-vpv-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 71 of 71, safety 42 of 42, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T021950Z-vpvts-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 69 of 69, safety 29 of 29, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T022003Z-vpvts-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 79 of 79, safety 42 of 42, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T022015Z-vpvtv-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 32 of 32, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T022026Z-vpvtv-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 73 of 73, safety 52 of 52, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T022038Z-vtv-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 55 of 55, safety 27 of 27, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T022049Z-vtv-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 71 of 71, safety 42 of 42, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T022100Z-vtvtv-gcc-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 32 of 32, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T022111Z-vtvtv-llvm-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 73 of 73, safety 52 of 52, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T022123Z-s000-gcc-wrong-lane-m4b` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T022128Z-vdotr-gcc-sum-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 14 of 14, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T022138Z-vdotr-llvm-sum-m4b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 71 of 71, safety 24 of 24, termination 2 of 2 |  |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T022148Z-vdotr-gcc-wrong-sum-m4b` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees |  | holds. the series m4b belongs to an earlier version of the tool |
| `20261230T022153Z-vdotr-llvm-wrong-sum-m4b` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 10 of 10 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees |  | holds. the series m4b belongs to an earlier version of the tool |

## m4c

64 attempts, run by [`1e2a2291`](https://github.com/windtf/invexalign/commit/1e2a22915f987027a359a0b5107b352471bfa2c12780a31d5de88f8012654346). Checked again by [`f0c6650c`](https://github.com/windtf/invexalign/commit/f0c6650ce392c2ddea46995f3e5202a2bd7603dd280dbc79646a85a1889933b7) with the rules `8a503105175d`.

- `parity/series/m4c.json`: SHA-256 `151c6a9aa03b2d2ce5418929f48b31640263811613e5ddead313a615567021f1`
- `parity/attempts/candidate/m4c.json`: SHA-256 `10a5197ff2e38b12b4c22c79a4adef7a9ca8a9d8214144b6cd98657d3bd720e6`

| Attempt | It said | Check without packages | Check from the programs | Graph | Obligations that hold | Independent runs | Counted then | Today |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `20261230T124903Z-paper_example-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 6 edges | equivalence 74 of 74, safety 32 of 32, termination 2 of 2 |  |  | counts |
| `20261230T124934Z-strlen-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 17 edges | equivalence 235 of 235, safety 22 of 49, termination 0 of 2 |  |  | counts |
| `20261230T124949Z-aplas17-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 6 edges | equivalence 103 of 103, safety 45 of 45, termination 4 of 4 |  |  | counts |
| `20261230T125017Z-s000-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  |  | counts |
| `20261230T125032Z-s000-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 77 of 77, safety 32 of 32, termination 2 of 2 |  |  | counts |
| `20261230T125043Z-s1112-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  |  | counts |
| `20261230T125055Z-s1112-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 75 of 75, safety 32 of 32, termination 2 of 2 |  |  | counts |
| `20261230T125108Z-s112-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 74 of 74, safety 45 of 45, termination 2 of 2 |  |  | counts |
| `20261230T125123Z-s112-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 49 of 49, safety 18 of 18, termination 2 of 2 |  |  | counts |
| `20261230T125142Z-s121-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 68 of 68, safety 45 of 45, termination 2 of 2 |  |  | counts |
| `20261230T125156Z-s121-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 7 edges | equivalence 102 of 102, safety 56 of 56, termination 4 of 4 |  |  | counts |
| `20261230T125212Z-s1221-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 64 of 64, safety 27 of 27, termination 2 of 2 |  |  | counts |
| `20261230T125227Z-s1221-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 68 of 68, safety 27 of 27, termination 2 of 2 |  |  | counts |
| `20261230T125240Z-s122-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 99 of 99, safety 51 of 51, termination 2 of 2 |  |  | counts |
| `20261230T125258Z-s122-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 51 of 51, safety 12 of 18, termination 2 of 2 |  |  | counts |
| `20261230T125318Z-s1251-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 59 of 59, safety 47 of 47, termination 2 of 2 |  |  | counts |
| `20261230T125334Z-s1251-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 72 of 72, safety 47 of 47, termination 2 of 2 |  |  | counts |
| `20261230T125353Z-s127-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 5 edges | equivalence 86 of 86, safety 120 of 120, termination 2 of 2 |  |  | counts |
| `20261230T125407Z-s127-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 49 of 49, safety 24 of 24, termination 2 of 2 |  |  | counts |
| `20261230T125423Z-s1281-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 67 of 67, safety 47 of 47, termination 2 of 2 |  |  | counts |
| `20261230T125438Z-s1281-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 80 of 80, safety 47 of 47, termination 2 of 2 |  |  | counts |
| `20261230T125455Z-s1351-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 55 of 55, safety 27 of 27, termination 2 of 2 |  |  | counts |
| `20261230T125507Z-s1351-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 75 of 75, safety 42 of 42, termination 2 of 2 |  |  | counts |
| `20261230T125521Z-s162-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 69 of 69, safety 56 of 56, termination 2 of 2 |  |  | counts |
| `20261230T125534Z-s162-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 7 edges | equivalence 104 of 104, safety 68 of 68, termination 4 of 4 |  |  | counts |
| `20261230T125550Z-s173-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 7 edges | equivalence 96 of 96, safety 43 of 43, termination 4 of 4 |  |  | counts |
| `20261230T125601Z-s173-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 88 of 88, safety 33 of 33, termination 2 of 2 |  |  | counts |
| `20261230T125615Z-s176-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 14 edges | equivalence 517 of 517, safety 147 of 147, termination 13 of 13 |  |  | counts |
| `20261230T125718Z-s176-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 5 edges | equivalence 85 of 85, safety 26 of 26, termination 5 of 5 |  |  | counts |
| `20261230T125749Z-s2244-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 70 of 70, safety 67 of 67, termination 2 of 2 |  |  | counts |
| `20261230T125804Z-s2244-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 4 nodes, 7 edges | equivalence 108 of 108, safety 80 of 80, termination 4 of 4 |  |  | counts |
| `20261230T125820Z-s243-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 49 of 49, safety 26 of 26, termination 2 of 2 |  |  | counts |
| `20261230T125845Z-s243-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 74 of 74, safety 89 of 89, termination 2 of 2 |  |  | counts |
| `20261230T125904Z-s251-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 32 of 32, termination 2 of 2 |  |  | counts |
| `20261230T125916Z-s251-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 73 of 73, safety 52 of 52, termination 2 of 2 |  |  | counts |
| `20261230T125929Z-s3251-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 91 of 91, safety 91 of 91, termination 2 of 2 |  |  | counts |
| `20261230T125952Z-s3251-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 51 of 51, safety 26 of 26, termination 2 of 2 |  |  | counts |
| `20261230T130019Z-s351-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 2 nodes, 16 edges | equivalence 360 of 360, safety 786 of 786 |  |  | counts |
| `20261230T130408Z-s351-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 63 of 63, safety 35 of 35, termination 2 of 2 |  |  | counts |
| `20261230T130418Z-s452-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 79 of 79, safety 27 of 27, termination 2 of 2 |  |  | counts |
| `20261230T130435Z-s452-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 45 of 45, safety 18 of 18, termination 2 of 2 |  |  | counts |
| `20261230T130458Z-s453-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 80 of 80, safety 22 of 22, termination 2 of 2 |  |  | counts |
| `20261230T130515Z-s453-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 51 of 51, safety 16 of 16, termination 2 of 2 |  |  | counts |
| `20261230T130538Z-sum1d-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 51 of 51, safety 9 of 9, termination 2 of 2 |  |  | counts |
| `20261230T130550Z-sum1d-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 67 of 67, safety 14 of 14, termination 2 of 2 |  |  | counts |
| `20261230T130602Z-vdotr-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 50 of 50, safety 14 of 14, termination 2 of 2 |  |  | counts |
| `20261230T130613Z-vdotr-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 65 of 65, safety 24 of 24, termination 2 of 2 |  |  | counts |
| `20261230T130624Z-vpvpv-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 32 of 32, termination 2 of 2 |  |  | counts |
| `20261230T130637Z-vpvpv-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 73 of 73, safety 52 of 52, termination 2 of 2 |  |  | counts |
| `20261230T130650Z-vpv-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 55 of 55, safety 27 of 27, termination 2 of 2 |  |  | counts |
| `20261230T130703Z-vpv-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 71 of 71, safety 42 of 42, termination 2 of 2 |  |  | counts |
| `20261230T130716Z-vpvts-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 69 of 69, safety 29 of 29, termination 2 of 2 |  |  | counts |
| `20261230T130730Z-vpvts-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 79 of 79, safety 42 of 42, termination 2 of 2 |  |  | counts |
| `20261230T130743Z-vpvtv-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 32 of 32, termination 2 of 2 |  |  | counts |
| `20261230T130756Z-vpvtv-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 73 of 73, safety 52 of 52, termination 2 of 2 |  |  | counts |
| `20261230T130809Z-vtv-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 55 of 55, safety 27 of 27, termination 2 of 2 |  |  | counts |
| `20261230T130822Z-vtv-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 71 of 71, safety 42 of 42, termination 2 of 2 |  |  | counts |
| `20261230T130834Z-vtvtv-gcc-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 32 of 32, termination 2 of 2 |  |  | counts |
| `20261230T130846Z-vtvtv-llvm-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 73 of 73, safety 52 of 52, termination 2 of 2 |  |  | counts |
| `20261230T130900Z-s000-gcc-wrong-lane-m4c` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees |  | counts |
| `20261230T130909Z-vdotr-gcc-sum-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 56 of 56, safety 14 of 14, termination 2 of 2 |  |  | counts |
| `20261230T130926Z-vdotr-llvm-sum-m4c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 71 of 71, safety 24 of 24, termination 2 of 2 |  |  | counts |
| `20261230T130938Z-vdotr-gcc-wrong-sum-m4c` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees |  | counts |
| `20261230T130944Z-vdotr-llvm-wrong-sum-m4c` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 10 of 10 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees |  | counts |

