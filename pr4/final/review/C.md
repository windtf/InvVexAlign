# C: A check passes, and one comparison has nothing to show

On `b56f3b99bc4f0a81fb7b9b7f3a41976812b4a25efbd2852aac7a6899ccc97da5`, which has the fault, 5 of 13 tests fail.  
On `8a2a17baf8d86e0df0eac897007d53fbafe7e98216be2962cfe26514a245f6c1`, which has the repair, 13 of 13 pass.

To repeat all of it: `make review FINDING=C`. [C.json](C.json) has the full record of each test.

| Row | Test and parameter | What was changed | On `b56f3b99` | Here | Status |
| --- | --- | --- | --- | --- | --- |
| C1 | `test_c1_a_complete_series_does_not_hide_the_gap` | the same, next to a complete series | fails: candidate: 5 of 5 series are as they were published assert (0 == 1) + where 0 = Did(command='python parity/candidate.py check --e… | passes | PASS |
| C1 | `test_c1_a_launch_alone_is_no_outcome` | the runner was killed when 20261230T181548Z-vdotr-gcc-wrong-sum-interrupted started, and nothing is left of that run | fails: candidate: the series interrupted, not published yet: 1 comparisons asked for, 1 attempts known c7ac875f46b4c6cb6b8c35daab5405e75… | passes | PASS |
| C2 | `test_c2_a_proof_of_one_comparison_says_nothing_about_another`<br>once | s000-gcc has 1 good runs, and the only run of vdotr-gcc-wrong-sum is lost | fails: candidate: the series partly, not published yet: 2 comparisons asked for, 2 attempts known 8e41c4fdcc5bb1a22a4ccdd7aad560acb240a8… | passes | PASS |
| C2 | `test_c2_a_proof_of_one_comparison_says_nothing_about_another`<br>twice | s000-gcc has 2 good runs, and the only run of vdotr-gcc-wrong-sum is lost | fails: candidate: the series partly, not published yet: 2 comparisons asked for, 3 attempts known 8e41c4fdcc5bb1a22a4ccdd7aad560acb240a8… | passes | PASS |
| C3 | `test_c3_a_good_run_after_a_lost_one_is_enough` | 20261230T182126Z-vdotr-gcc-wrong-sum-retried is lost, and 20261230T182129Z-vdotr-gcc-wrong-sum-retried came after it | fails: candidate: the series retried, not published yet: 1 comparisons asked for, 2 attempts known f41288ff2364d9d44fb026aca83bb563cbf82… | passes | PASS |
| C4 | `test_c4_a_run_that_was_out_of_time_is_an_outcome` | nothing. 20261230T182259Z-s000-gcc-unanswered is a genuine run that was stopped after its second | passes | passes | PASS (a control) |
| C5 | `test_c5_a_published_file_cannot_be_given_up`<br>absent-the failed run | the packed file of 20261230T182354Z-s000-gcc-control, the failed run, is absent. 20261230T182355Z-s000-gcc-control is in order | passes | passes | PASS (a control) |
| C5 | `test_c5_a_published_file_cannot_be_given_up`<br>absent-the proof | the packed file of 20261230T182355Z-s000-gcc-control, the proof, is absent. 20261230T182354Z-s000-gcc-control is in order | passes | passes | PASS (a control) |
| C5 | `test_c5_a_published_file_cannot_be_given_up`<br>corrupt-the failed run | the packed file of 20261230T182354Z-s000-gcc-control, the failed run, is corrupt. 20261230T182355Z-s000-gcc-control is in order | passes | passes | PASS (a control) |
| C5 | `test_c5_a_published_file_cannot_be_given_up`<br>corrupt-the proof | the packed file of 20261230T182355Z-s000-gcc-control, the proof, is corrupt. 20261230T182354Z-s000-gcc-control is in order | passes | passes | PASS (a control) |
| C6 | `test_c6_a_complete_series_passes` | nothing | passes | passes | PASS (a control) |
| C6 | `test_c6_a_larger_request_names_what_is_missing` | the check is asked for sum1d-gcc, sum1d-llvm, vdotr-gcc as well | passes | passes | PASS (a control) |
| C6 | `test_c6_a_series_that_asks_for_nothing_is_not_complete` | the frozen series asks for no comparison | passes | passes | PASS (a control) |
