# R8-AVX: Nobody checks what code with AVX loads and stores

On `93356de190891d55b7e6f3c9eae679e24c8791e2d1488e8204bc8e4139c4f1ac`, which has the fault, 6 of 8 tests fail.  
On `3e15b67dfe084f49861c6e99b80deb5c81f242b30d6640fd9443f9c5f830ab34`, which has the repair, 8 of 8 pass.

To repeat all of it: `make review FINDING=R8-AVX`. [R8-AVX.json](R8-AVX.json) has the full record of each test.

| Row | Test and parameter | What was changed | On `93356de1` | Here | Status |
| --- | --- | --- | --- | --- | --- |
|  | `test_the_evidence_lists_every_load_up_to_the_fault` |  | fails: KeyError: 'accesses' | passes | PASS |
|  | `test_a_load_by_avx_that_the_lifter_overlooked_is_noticed`<br>historical |  | fails: assert ('agrees', 'agrees') == ('disagrees', 'agrees') At index 0 diff: 'agrees' != 'disagrees' Full diff: ( - 'disagrees', ? ---… | passes | PASS |
|  | `test_a_load_by_avx_that_the_lifter_overlooked_is_noticed`<br>strict |  | fails: assert ('agrees', 'agrees') == ('disagrees', 'agrees') At index 0 diff: 'agrees' != 'disagrees' Full diff: ( - 'disagrees', ? ---… | passes | PASS |
|  | `test_functions_that_are_read_right_are_confirmed`<br>native |  | passes | passes | PASS (a control) |
|  | `test_functions_that_are_read_right_are_confirmed`<br>unicorn |  | passes | passes | PASS (a control) |
|  | `test_only_the_processor_confirms_a_difference_between_functions_with_avx` |  | fails: KeyError: 'accesses' | passes | PASS |
|  | `test_then_the_verdict_stays_open` |  | fails: with P = 0x50d503df48a0, return value is 0x8bb6b546 on the left and 0x8bb6b547 on the right assert ('DIFFERENT',...unterexample')… | passes | PASS |
|  | `test_unicorn_reads_the_code_itself_to_see_that_it_is_not_for_it` |  | fails: assert (('agrees', 'agrees') == ('skipped', 'agrees') At index 0 diff: 'agrees' != 'skipped' Full diff: ( - 'skipped', + 'agrees'… | passes | PASS |
