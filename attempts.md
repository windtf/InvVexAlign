# Every published run, and what it is worth today

Each run was checked twice more, in new processes, from its packed file alone. The first check has no installed package and needs only Python and the solver. The second one lifts both programs again and runs the input of a difference on both. *Today* is what the rules of the repaired version say.

The packed files are in Git. [handoff.json](handoff.json) has the command that brings each one, and its SHA-256.

## m3

2 attempts, run by [`d9bf3bb2`](https://github.com/windtf/invexalign/commit/d9bf3bb2a9774b131bbaf7a3ab9b32cfae92e5dd0ec7e5c95740746f7d726a43). Checked again by [`fbd87a01`](https://github.com/windtf/invexalign/commit/fbd87a0125e7e8bcb513c1de6472700066e57c9b8b42a0940d5dc3dcf97dc88b) with the rules `c5f8a9c8cb1f`.

- `parity/series/m3.json`: SHA-256 `d6c38386548f9c5d14a42c1f0592138787b22cc354b93383b37505c44b96efe1`
- `parity/attempts/candidate/m3.json`: SHA-256 `8c125c9777a5f017930b6a5b281456b3dfffbea0edd58b2f95fb8958be2bb7eb`
- `parity/published/m3.json`: SHA-256 `984d473585ee760e761bde6258f630c3c8a8d6f5c0a85c66e5a213dcd88d8645`

| Attempt | It said | Check without packages | Check from the programs | Graph | Obligations that hold | Independent runs | Today |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `20261229T105418Z-s000-gcc-wrong-lane-m3` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees | holds. the series m3 belongs to an earlier version of the tool |
| `20261229T105428Z-s000-gcc-m3` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  | holds. the series m3 belongs to an earlier version of the tool |

## m3b

2 attempts, run by [`e786493f`](https://github.com/windtf/invexalign/commit/e786493ff5f255232ca8b5c1b918ba13b652a2ee0d2b754f8faa142a81c13ba1). Checked again by [`fbd87a01`](https://github.com/windtf/invexalign/commit/fbd87a0125e7e8bcb513c1de6472700066e57c9b8b42a0940d5dc3dcf97dc88b) with the rules `c5f8a9c8cb1f`.

- `parity/series/m3b.json`: SHA-256 `6d4c0fdec69996692e5af825bfaaaa3935f53e36873b24afbc9bb02c76c5ab51`, the one that the review pins
- `parity/attempts/candidate/m3b.json`: SHA-256 `7706e834c7ac41575964e3861584f242d83bf11d30e6eff31eae649d36c9e7a3`, the one that the review pins
- `parity/published/m3b.json`: SHA-256 `038f5c7dc2d7e982376817cbcc0cef60d40f746cbff9f5bd14e40e770b1671d3`

| Attempt | It said | Check without packages | Check from the programs | Graph | Obligations that hold | Independent runs | Today |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `20261229T123341Z-s000-gcc-wrong-lane-m3b` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees | holds. the series m3b belongs to an earlier version of the tool |
| `20261229T123357Z-s000-gcc-m3b` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  | holds. the series m3b belongs to an earlier version of the tool |

## m3c

2 attempts, run by [`f67422f6`](https://github.com/windtf/invexalign/commit/f67422f6f1df76116e04e36c31c3da32b2d98096b0cf7764cf47207f5d96b2a9). Checked again by [`fbd87a01`](https://github.com/windtf/invexalign/commit/fbd87a0125e7e8bcb513c1de6472700066e57c9b8b42a0940d5dc3dcf97dc88b) with the rules `c5f8a9c8cb1f`.

- `parity/series/m3c.json`: SHA-256 `3dbdc3fb07f1e76a777e22cf5c1f4d00c7d4e18e2fc510730cac00c01725d3d9`, the one that the review pins
- `parity/attempts/candidate/m3c.json`: SHA-256 `d0b7ea6a56498756c316cbd54b37b747f428a786cb426f36ac4bfd4cb44b5936`, the one that the review pins
- `parity/published/m3c.json`: SHA-256 `c826466d6d062ad117cb95392e947251894ae37a7fd45ba9c4064d5886e5a10c`, the one that the review pins

| Attempt | It said | Check without packages | Check from the programs | Graph | Obligations that hold | Independent runs | Today |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `20261229T211708Z-s000-gcc-m3c` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  | holds. the series m3c belongs to an earlier version of the tool |
| `20261229T211723Z-s000-gcc-wrong-lane-m3c` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees | holds. the series m3c belongs to an earlier version of the tool |

## m3d

2 attempts, run by [`d4869922`](https://github.com/windtf/invexalign/commit/d4869922e8029fcd82222f06638b9e46ea2e6380649a2a8802aba296717c9fca). Checked again by [`fbd87a01`](https://github.com/windtf/invexalign/commit/fbd87a0125e7e8bcb513c1de6472700066e57c9b8b42a0940d5dc3dcf97dc88b) with the rules `c5f8a9c8cb1f`.

- `parity/series/m3d.json`: SHA-256 `feb5cdb95091539e44f3323fdc0ecc160a43364c917748a7ddde83531ccf792e`
- `parity/attempts/candidate/m3d.json`: SHA-256 `69df154e373b99aae35e27c7fb03ba7345a8954ab37ce58cff91cd6794c85936`
- `parity/published/m3d.json`: SHA-256 `7ae44dda7b8a9fc912bf3900dc0364940fe1ed71d46430fc3c30400bd29813e4`

| Attempt | It said | Check without packages | Check from the programs | Graph | Obligations that hold | Independent runs | Today |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `20261230T081658Z-s000-gcc-m3d` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  | holds. the series m3d belongs to an earlier version of the tool |
| `20261230T081710Z-s000-gcc-wrong-lane-m3d` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees | holds. the series m3d belongs to an earlier version of the tool |

## m3e

2 attempts, run by [`2acc7b68`](https://github.com/windtf/invexalign/commit/2acc7b68ef07b6ad82df315ce9958eaeeec636e4ac3462c1ee3d4d3ab6b25c8c). Checked again by [`fbd87a01`](https://github.com/windtf/invexalign/commit/fbd87a0125e7e8bcb513c1de6472700066e57c9b8b42a0940d5dc3dcf97dc88b) with the rules `c5f8a9c8cb1f`.

- `parity/series/m3e.json`: SHA-256 `d67037721b92c3aa25f3d026ac56c3dd174247037b18cba1ac3a2d34c6b5e784`
- `parity/attempts/candidate/m3e.json`: SHA-256 `ad7af073c023c01e2a26d66fe28bd7402e83be8e2c0abe2c94492a0670fe873b`
- `parity/published/m3e.json`: SHA-256 `eb6eb3f848b549d454fb66c16263c045564999806ec5afab0d2b321f45302e6e`

| Attempt | It said | Check without packages | Check from the programs | Graph | Obligations that hold | Independent runs | Today |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `20261230T102224Z-s000-gcc-m3e` | EQUIVALENT | accepts EQUIVALENT | accepts EQUIVALENT | 3 nodes, 4 edges | equivalence 62 of 62, safety 22 of 22, termination 2 of 2 |  | counts |
| `20261230T102242Z-s000-gcc-wrong-lane-m3e` | DIFFERENT | accepts DIFFERENT, and leaves it unconfirmed | accepts DIFFERENT | none | no proof. 7 of 7 earlier questions got the same answer | left in unicorn: agrees<br>right in unicorn: agrees | counts |

