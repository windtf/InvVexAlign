# MOVSS: A move between two registers changes more than the processor does

On `fe53001a7e744fb21da99cdc18e7711d003f881523d5bc3bce30f9816c8a05ac`, which has the fault, 3 of 6 tests fail.  
On `b56f3b99bc4f0a81fb7b9b7f3a41976812b4a25efbd2852aac7a6899ccc97da5`, which has the repair, 6 of 6 pass.

To repeat all of it: `make review FINDING=MOVSS`. [MOVSS.json](MOVSS.json) has the full record of each test.

| Row | Test and parameter | What was changed | On `fe53001a` | Here | Status |
| --- | --- | --- | --- | --- | --- |
|  | `test_movss_between_registers_keeps_the_upper_lanes`<br>merge_like_a_load |  | passes | passes | PASS (a control) |
|  | `test_movss_between_registers_keeps_the_upper_lanes`<br>merge_like_a_store |  | fails: assert 'UNKNOWN' == 'EQUIVALENT' - EQUIVALENT + UNKNOWN | passes | PASS |
|  | `test_the_answer_of_the_wrong_reading_is_a_difference`<br>merge_like_a_load |  | passes | passes | PASS (a control) |
|  | `test_the_answer_of_the_wrong_reading_is_a_difference`<br>merge_like_a_store |  | fails: all 11 obligations hold assert 'EQUIVALENT' == 'DIFFERENT' - DIFFERENT + EQUIVALENT | passes | PASS |
|  | `test_the_two_encodings_are_really_two` |  | passes | passes | PASS (shows no old fault) |
|  | `test_a_proof_about_a_wrong_reading_fails_when_the_code_is_read_again`<br>movss-x86 |  | fails: assert 0 == 1 + where 0 = main(['recheck', 'movss-x86', '--regenerate']) | passes | PASS |
