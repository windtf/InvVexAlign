# B-M4: A saved answer closes an open claim of a proof

On `d5bedb824545c95de61559ce25b6b85d572c57319997430318e99fd5f6b143fc`, which has the fault, 2 of 5 tests fail.  
On `3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34`, which has the repair, 5 of 5 pass.

To repeat all of it: `make review FINDING=B-M4`. [B-M4.json](B-M4.json) has the full record of each test.

| Row | Test and parameter | What was changed | On `d5bedb82` | Here | Status |
| --- | --- | --- | --- | --- | --- |
| B2 | `test_b2_no_record_closes_an_open_claim` | {"file": "m4-8a503105175d.json", "about": "20261229T150115Z-s122-llvm-m4", "was": {"claims": ["equivalence", "termination"], "open": {"safety": 6}},… | fails: it repeats the changed record assert ('20261229T150...-s122-llvm-m4' == '20261229T150...-s122-llvm-m4' 20261229T150115Z-s122-llvm… | passes | PASS |
| B5 | `test_b5_a_record_is_no_substitute_for_evidence_that_nobody_can_get` | the packed files cannot be had, because evidence/m4 is not there | passes | passes | PASS (a control) |
| C1 | `test_c1_a_check_without_any_evidence_names_all_64_comparisons` | none of the 64 packed files is here | passes | passes | PASS (a control) |
| C5 | `test_c5_a_check_names_the_comparison_whose_file_the_branch_lacks` | the branch has 63 of the 64 packed files, and not 20261229T150115Z-s122-llvm-m4.tar.xz | fails: candidate: the series m4, published in commit 68883db19e65218577cbbeac79a3f44f4a478938fa10809b9dfcca751291bd65: 1 comparisons ask… | passes | PASS |
|  | `test_the_ledger_is_the_one_that_the_review_names` |  | passes | passes | PASS (a control) |
