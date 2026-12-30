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

