# The reviews of PRs 1 to 4

The first review found nine faults, R1 to R9, and the second one found three more, R10 to R12. The third one found three records that were believed too easily, and calls them A, B and C. A follow-up found two more ways past the repair of A. They belong to row A5 of that review, so this page calls them A5. It says for each one what was wrong, what holds now, and which evidence there is. A finding has its section here once its repair is in this branch.

`make review` repeats the evidence. For each finding it unpacks the commit that had the fault, puts today's tests into it, and runs them there and here. [review.toml](review.toml) names the commits, the tests and the files that the old commit needs to run them. [review.json](review.json) keeps how each test ended on the old code, with its complaint. A *control* is a genuine case that has to pass on both sides. It shows that the others fail because of the finding, and not because they cannot run there. For each test and each parameter, `runs/review/` then says what was changed and what was not, what each side did, what was expected, and which control goes with it.

Two of the old commits, `fe53001a` and `b49470e3`, need Python 3.13, because one line of their search calls `itertools.batched` with an argument that Python 3.12 does not know. The project promises 3.12, so that was a fault of its own. Commit `3a70b34` repairs it. So that `make review` can still show the old faults with Python 3.12, it adds one file with this function to the unpacked source. It changes no file of the old commit, and the rows name the file with its digest.

## R1: A changed label can hide an open question of a proof

**What was wrong.** Every question of a proof has a row in `obligations/index.json`. The row says what kind of question it is, and the checker decided by that word whether the claim of equivalence needs it. The word came from the bundle. So an open question about the results could be called a `rank`, which only matters for termination, and the bundle was accepted. The tool never wrote such a bundle. But the checker is there for bundles that somebody else wrote.

**What holds now.** The checker believes nothing that a bundle says about its own proof. From the block semantics, the contract, the graph and the facts it works out which questions there are, what each one is for, and which answer it needs. The index has to say exactly the same. Bitwuzla gets every question again, and the claims have to follow from the answers that it gives now. The report keeps two numbers apart: how many questions got the answer on record, and how many obligations hold.

A bundle can still be a flawless proof of an easier question. `aligncheck recheck FOLDER --case FILE` holds it against a case file from outside.

**Evidence.** Commit `d8ce332`. On `fe53001a`, 80 of 98 tests fail. In 57 of them the old checker accepts a bundle that it should refuse. In the others it stumbles over the changed row, or refuses it with a less exact reason. The kinds of question are all covered: `test_an_open_question_stays_open_whatever_it_is_called` takes every kind that the claim needs and calls it by every kind that it does not need, for both profiles. The controls are `test_the_real_proof_is_accepted` and `test_an_open_question_about_something_else_does_not_spoil_a_proof`. Two bundles that the old checker accepted are stored as `tests/accepted_once/relabelled-toy` and `relabelled-x86`. The second is about machine code: a function that returns one wrong bit.

    make review FINDING=R1

**Checked again.** Both proofs in `proofs/` are accepted, also with `--regenerate` and with their case files. They come from an older version of the tool and have one question less than today's, the one from R3. The checker asks it as well.

## R2: A distance outside 64 bits makes a wrong shortcut about memory look proved

**What was wrong.** To make a question about memory easier, the tool can put addresses into groups and say how far apart two of them are. Bitwuzla first proves that the groups are right, and then answers the easier question. The solver counts with 64 bits, so for it a distance of 0 to 2^64 is a distance of 0 to 0, and "outside of it" says nothing about the rest. The reader in Python counted without a limit, and for it this distance ruled out that two addresses are equal. So a load could miss the store right before it.

**What holds now.** There is one strict way to write such a shortcut down. A distance is a signed number of 64 bits, a range has a first and a last number and is not empty, and nothing else is read. The solver and the tool work out from the same numbers, modulo 2^64, which addresses can be equal.

**Evidence.** Commit `c3f6a69`. On `fe53001a`, 35 of 118 tests fail. In two the old checker accepts the bundle from the review, once for toy functions and once for machine code (`tests/accepted_once/gap-toy` and `gap-x86`). In 24 it takes a layout that has no meaning. The controls are `test_the_same_order_in_other_registers_is_a_proof` and `test_a_layout_is_still_used_where_it_helps`: a store and a load in the right order are still proved equal, for x86-64 and AArch64, and with a shortcut. `test_a_gap_means_the_same_to_both` compares the two readings for distances near every corner, and `test_two_unsat_parts_never_stand_for_a_satisfiable_question` does that for random questions about memory.

    make review FINDING=R2

**Checked again.** The two proofs in `proofs/` have no such shortcut. Proofs for the 59 comparisons do. None had been committed, and those that count will be made with the repaired code.

## R3: A contract without anything to compare is accepted

**What was wrong.** A contract could name no result and only memory that the caller does not see, or that nobody may write. Any two functions that keep to their memory are equal under it. The same goes for a buffer whose length an assumption fixes to 0.

**What holds now.** A contract needs a result, or a buffer that the caller sees and the function may write. The parser refuses any other. Where the length is an input, that is not enough, so every proof has one more question, `entry-output`: some allowed input has to leave a byte to compare. It needs the answer "sat". A buffer of length 0 is still a legal input, and the proof still covers it.

**Evidence.** Commit `5482b81`. On `fe53001a`, 19 of 22 tests fail. In six of them the old code proves or accepts something about nothing, and four of these are stored: `tests/accepted_once/empty-toy`, `empty-x86`, `zero-toy` and `zero-x86`. Seven ask the contract for something that it could not say before. The controls are `test_an_empty_buffer_stays_part_of_the_proof`, where a function goes wrong only for length 0 and is not proved, `test_a_result_is_enough_and_needs_no_question`, and `test_a_wrong_case_is_refused_with_a_useful_message[no output at all]`.

    make review FINDING=R3

**Checked again.** None of the 40 cases of this project and none of the 59 comparisons has such a contract. In the historical profile all of memory is compared.

## R5: A record of the authors' checker can agree with itself and answer another question

**What was wrong.** A run of the authors' checker counted if its records agreed with each other. So a copy with every record changed in the same way counted too, although it was about another theorem, or showed no proof at all.

**What holds now.** The program works out by itself what the run had to be: the contract with its digest, the command, the settings of the search, the files, the image, the budget and the name. It compares that with the request, with the command that GNU time measured, and with the process that was running. A log counts as a proof only if it shows one. `parity/success.py` follows the whole log. The alignment has to lead through both programs, every step needs an answer that still stands at the end, and the start and the end have to say what the theorem says.

| Change in a copy of the genuine record | Before | Now |
| --- | --- | --- |
| The proof is cut out, and the last line stays | counted | "the log says that the programs are equivalent, but it shows no finished proof" |
| The length is less than 1, in both copies of the command | counted | "the command is not the one that the contract calls for" |
| The digest belongs to another contract | counted | "the run was about another contract than the one of this comparison" |
| GNU time measured a command with a limit of three seconds | counted | "the command that was measured is not the one that was asked for" |

**Evidence.** Commit `8d7f667`. On `74224ece`, 17 of 57 tests fail. Sixteen of them show the fault, and one asks for a new command, `lost`, which records a launch that something outside cut off. The control is `test_the_real_run_counts`: the genuine run counts on both sides.

    make review FINDING=R5

**Judged again.** All 44 runs that have ended in the main series. The three proofs stay: `paper_example` with 128 steps, `strlen` with 1,056 and `aplas17` with 412, and each step has a yes from the solver. Of the archived logs of the TSVC pairs, 55 of 56 show a finished proof. The one without is the baseline of `s351`, which ran out of time.

Two more things changed on the way:

- A run that crashed close to its memory limit no longer counts as "out of memory". The record gives the signal and how much memory was in use. Only four runs say themselves that memory ran out.
- The seed that the tool drew stands beside the zero that it was asked for, which means "draw one".

**The old proof of `paper_example`.** It holds under the old contract, which keeps the buffer away from the image of the program. The theorem has no such condition: B = 0x601038 with N = 1 is one of its inputs. The report now says so, and counts no proof of the theorem for the tool as it was before this work.

## R6: A load from constant memory loses its alignment fault

**What was wrong.** The lifter reads constants from the file, so a formula has a number where the code has a load. The number came first, and the question whether the address is aligned was never asked. The review saw this in the source and with a compiler, but did not run it through the tool. It does lead to a wrong proof: the tool called a function with `movaps` from an odd address equivalent to one with `movups`. The processor stops the first and not the second.

**What holds now.** The address is checked first, and only if the load happens at all. An instruction for which VEX notes a fault must have had its address checked. Otherwise the function is refused.

**Evidence.** Commit `723783e`. On `fe53001a`, 23 of 86 tests fail. In eleven of them the old tool proves two functions equivalent although the processor stops at least one of them. `fixtures/src/constants.c` has 26 functions that load sixteen constant bytes: aligned or not, all zeros or not, with an address in the instruction, in a register or from an input, and behind a test. Each one also runs on the processor, and the signal, its address and the result have to agree with the lifted function. The controls are `test_an_aligned_constant_changes_nothing`, and `test_a_constant_load_ends_as_it_does_on_the_processor[aligned_zeros_0]` and `test_a_constant_load_ends_as_it_does_on_the_processor[any_zeros_1]`. The wrong proof is stored as `tests/accepted_once/fault-x86`. It holds for the semantics that it came with, so only `recheck --regenerate` can refuse it.

    make review FINDING=R6

**Checked again.** Both proofs in `proofs/` are accepted with `--regenerate`, so their semantics have not changed.

## R8: A run on the processor has no list of its loads and stores

**What was wrong.** A `DIFFERENT` verdict needs a run of each function that has nothing to do with the lifter. Unicorn reports every load and store, and the tool compared them with the lifted code. The processor only showed the registers and the memory at the end. So with `--native` as the only witness, nobody noticed a load whose value is not used, a store that is undone later, or a load that is wider than it should be.

**What holds now.** The function runs on the processor a second time, one instruction at a time. Before each instruction the kernel hands over the registers, and Capstone says which places in memory the instruction uses. Together they give the address, the size, the direction and the order of each access. Nothing of this comes from the lifter. Then the debug registers of the processor have their say. They watch the first and the last byte of each access, which have to be touched, and the bytes on both sides of it, which must not. In another run they only look for stores, so nobody can call a store a load. The list is held against the contract, the image and the lifted code, and goes into the evidence.

If the processor cannot be asked, there is no list. The result of the run still counts, as before. But the evidence says for each side that this is open, and so do `verify`, `recheck` and `replay`. This is how it goes for AArch64 code in QEMU. If the processor contradicts the list, the input confirms nothing. That was different at first, and it is the subject of R11. A list that was altered later is refused as soon as the function runs again.

One thing stays unseen: a store that also loads what it is about to replace.

**Evidence.** Commit `6e378a2`. On `fe53001a`, 10 of 16 tests fail. `fixtures/src/unseen.c` has a function that reads beyond its word, one that writes there and puts the old value back, and one that loads twice as much as it should. The tests make the lifter overlook this: it takes each of them for a function that only loads the word. In three tests the old tool calls such a pair `DIFFERENT` on the word of the processor alone, although its account of one program is wrong. Now the verdict is `UNKNOWN`. The controls are `test_functions_that_are_read_right_are_confirmed`, and `test_what_the_lifter_overlooked_is_noticed[reads_beyond-unicorn]`, `test_what_the_lifter_overlooked_is_noticed[writes_and_restores-unicorn]` and `test_what_the_lifter_overlooked_is_noticed[loads_twice_as_much-unicorn]`, because Unicorn always noticed.

    make review FINDING=R8

**Checked again.** `tests/test_tracing.py` has lists that were worked out by hand for 32 instructions, five of them with AVX. It also runs all 1,684 examples for x86-64, and each list is the one of the lifted code. When somebody gets the width, the place or the direction of an access wrong, the processor contradicts. It did so once without being asked: Capstone calls `stmxcsr` a load.

## MOVSS: A move between two registers changes more than the processor does

**What was wrong.** Between two registers, `movss` can also have the encoding of a store. Compilers do not write it. The processor changes the lowest of four numbers either way. VEX takes the other three from register 0 if the encoding is that of a store. The review knew this from PR 4 and asked for the repair here. `movups` and `movdqu` have the same trouble: VEX clears the upper half of the YMM register, and the processor leaves it alone.

**What holds now.** The lifter keeps only the bytes that the instruction changes. The fourth such move, `movq`, is refused, because VEX does not know its encoding.

**Evidence.** Commit `65a690f`. On `fe53001a`, 3 of 6 tests fail. In one the old tool proves a function equivalent to one that returns another number. That proof is stored as `tests/accepted_once/movss-x86`. The controls are the same two tests for the encoding that compilers write, `test_movss_between_registers_keeps_the_upper_lanes[merge_like_a_load]` and `test_the_answer_of_the_wrong_reading_is_a_difference[merge_like_a_load]`. Eight new samples run on the processor and in Unicorn, one for each move that can have such an encoding, and a ninth shows the refusal.

    make review FINDING=MOVSS

**Checked again.** Both proofs in `proofs/` are accepted with `--regenerate`. None of the functions in the 59 comparisons has a move with this encoding.

## R10: A proof without an alignment is accepted

**What was wrong.** A proof is an induction over a graph that leads both functions from their start to their end. The checker looked at the graph only if it had an edge. So an empty graph passed, and the only questions left were whether the contract allows any input and how the functions can end. The solver answers them correctly, but the answers say nothing about what the functions compute. Somebody could take the evidence for two functions that differ, empty its graph, and get `ACCEPTED: EQUIVALENT` from both kinds of recheck. The tool never wrote such a bundle, because without a graph that fits its answer is `UNKNOWN`. But the code that writes a bundle would not have objected.

**What holds now.** No claim holds without a graph that leaves the start of both functions. One place decides this, `Proof.structure` in `outcome.py`. It looks at the graph itself, and the search, the writer and the checker all ask it. A check of the graph that nobody has made counts as one that failed. The writer works out from the graph which questions need an answer, so a list of answers that is too short is no proof either. And the nodes that a bundle names have to follow from the paths of its edges.

A run that ended without a graph keeps its verdict. It found a difference, or no alignment that fits, so it has nothing to prove. Its evidence is still accepted for what it is.

**Evidence.** Commit `c2f69e0`. On `b49470e3`, 31 of 65 tests fail. In 18 of them the old checker accepts a bundle without a graph: nine bundles, each checked from its files alone and with the programs lifted again. They are about functions with loops, functions that differ in one bit, and functions that are the same, in both profiles and in both versions of the evidence. `tests/unaligned/make.py` made them, with the questions and answers that go with an empty graph and with a manifest that fits. In eleven tests the old writer calls something a proof whose graph is missing, has no beginning, was never checked, or has questions that nobody asked. One is the script from the review, `tests/unaligned/check_empty_alignment.py`, byte for byte as it came. And one asks which graphs have a beginning: neither a node with the right name nor an edge back to the start is one.

The controls are `test_r10_1_the_reviewers_script[equal]` and `test_r10_1_the_reviewers_script[unequal]`, `test_r10_3_a_way_on_that_the_graph_leaves_out_is_found`, `test_r10_5_the_writer_turns_down_what_is_no_proof[second-same-whole-a finished proof]` and the same for `test_r10_5_the_writer_turns_down_what_is_no_proof[second-loops-whole-a finished proof]` and `test_r10_5_the_writer_turns_down_what_is_no_proof[second-loops-historical-whole-a finished proof]`, `test_r10_6_an_intact_proof_is_accepted`, `test_r10_6_the_first_two_proofs_still_hold`, `test_r10_6_an_open_claim_about_termination_stays_open` and `test_r10_6_a_run_without_a_graph_keeps_its_verdict`. Four tests show no fault of the old code: it already refused a graph that has edges, but none from the start.

    make review FINDING=R10

**Checked again.** Both proofs in `proofs/` have a graph, and are accepted in both ways.

## R11: Two runs on the processor that contradict each other confirm a difference

**What was wrong.** For one input a function runs on the processor at full speed first. Then it runs again while the debug registers watch its accesses, as often as it takes to ask about all of them. If a watched run did not agree with the first one, the tool took this for a list that it could not get. It dropped the list, called it open, and let the result of the first run confirm the difference. But a contradiction is not a gap. One of the two observations is wrong, and nobody knows which.

**What holds now.** The tool compares the runs with each other: how each one ended, every register, every byte of memory, the instructions and their accesses. If two of them do not agree, that is a *conflict*. It names the function, both runs and the first thing that differs. An input with a conflict confirms nothing, whatever other engines say, and nobody tries the same input again until it goes well. The tool goes on with the next input. If that one shows a difference without a conflict, the verdict is `DIFFERENT` and names that input. The first one stays on record as `unconfirmed-1.json`, and `verify`, `recheck` and `replay` all tell about it. If there is no such input, the verdict is `UNKNOWN`.

The same goes for evidence. A replay that meets a contradiction withdraws the confirmation, and a saved difference with a conflict in its own record is refused. If the processor cannot be watched at all, the list is still only open, as R8 says.

**Evidence.** Commit `b5beefb`. On `b49470e3`, 50 of 56 tests fail. The fault is always the same: right after a genuine run on the processor, before anybody has compared it, a test changes one thing that this run saw. The programs, the solver, the case and the other runs stay as they are. In eighteen tests a watched run returns another number. The other engines still see the true difference, in every order, and still the old tool calls the functions different. In twenty tests the runs differ in something else: a byte in memory, a signal instead of a return, an instruction, or an access that the debug registers deny. In seven a saved or fresh conflict does not keep the old checker from saying `ACCEPTED: DIFFERENT`, and in five nothing is left of an input that was in doubt.

The controls are `test_r11_1_a_real_difference_is_confirmed`, `test_r11_1_the_command_calls_it_different`, `test_r11_1_functions_that_are_equal_show_no_difference`, `test_r11_4_without_a_trace_the_evidence_stays_open` and `test_r11_5_the_genuine_evidence_is_confirmed_again`.

    make review FINDING=R11

**Checked again.** Nothing that was published rests on a run on the processor, because the runs for the 59 comparisons do not ask for one.

## A: A saved run can contradict the difference that it should confirm

**What was wrong.** The evidence for a difference has a row for each engine that ran each function. The row says that the engine agrees, and it holds what the function left behind there. The checker was content with one independent row on each side that fits. It held the others only against engines that ran again, and the processor runs only with `--native`. So the row of the processor could say that it agrees and give another return value, another byte, or no output at all, and the evidence was still accepted. The check without any engine did not notice a wrong row of Unicorn either.

**What holds now.** The file has to agree with itself before anything runs, whichever engines are at hand today. Every row that claims agreement must have left behind all that its side has on record: the return value, every byte of every buffer, and every other byte that counts. One row that says something else is enough to refuse the evidence. The reason names the engine, the function, the place and both values. A run that goes well today does not make up for such a row.

A row also has to be one that a run can leave behind. The tool knows its engines and which of them are independent, so no file can turn the lifted code into a witness for itself. A skipped engine has no result, and one that agrees has no complaint. The row of an engine that ran names the program and the machine code of its own bundle. An engine that was really skipped still takes nothing away from the others.

And an input stays the same input under another name. The tool works out from the file in which state the machine starts, and compares every register that a processor has and every byte that the functions may use. So other words for the same state make no new input, for example another number with the same meaning in the rule for all bytes that no list has. If a conflict is on record for the same start, the difference is not confirmed, and the search does not try such an input twice. A number that is not written down the way the tool writes it is refused, because it could pass for another one.

The list of loads and stores in a row is treated as before. If the same version of the engine runs again, both lists have to be equal. Another version may split a load into two, so a list of another version says nothing for or against the result.

**Evidence.** Commits `76938e7` and `6c89342`. On `15078a08`, 69 of 81 tests fail. All but three of them start from a genuine witness that Unicorn and the processor confirm on both sides. They change one thing in the file, make the manifest fit, and run the five commands of the review, each as a new process. In 56 of them the old checker accepts the changed copy when it lifts the programs again and runs Unicorn, and in 38 of these it does so with `--native` as well. In the other ten the changed row belongs to Unicorn. The checks with an engine run that one again and compare, so only the check without any engine passed over it. The last three are the search, which tried the same input again under another name and counted it, the reader, which made up the contents of a stack whose rule has the number 0, and the script from the review, `tests/witness/check_saved_evidence.py`, byte for byte as it came.

The controls are `test_a1_the_intact_witness_is_confirmed`, `test_a4_an_engine_that_was_really_skipped_changes_nothing` and `test_a5_another_input_still_decides`. Three more show what the old checker already refused, because it runs the lifted code again each time and compares whole rows: `test_a4_the_lifted_code_does_not_confirm_itself`, `test_a3_what_every_row_lacks_is_missing_all_the_same`, and a conflict that stands next to the word that the engine agrees, `test_a4_a_row_that_no_run_can_leave_behind[left-a conflict next to the word that it agrees]` and `test_a4_a_row_that_no_run_can_leave_behind[right-a conflict next to the word that it agrees]`.

    make review FINDING=A

**Checked again.** Nothing that this branch publishes has a witness. The two bundles in `proofs/` are proofs, and both are still accepted in both ways. The runs of the wrong lane belong to the next pull request, which holds every published one against the new rule.

## A5: Another file about the same input is forgotten when one file is replayed

**What was wrong.** A bundle can have several files about one start of the machine, because an input can have more than one name. `aligncheck replay` gets one of these files. Since the repair of A it also looked at the others, but only halfway. It asked them only if the chosen file was believed already. Take an input that nobody had confirmed yet, and a conflict about it that is on record in another file. If all went well today, the command said `reproduced` all the same (A5a). And it asked the others only for rows that call themselves a conflict. A row that says "agrees" next to another result is refused in the chosen file, and in any other file it went unnoticed (A5b).

**What holds now.** What counts is the input, and not the file. The command gathers every file of the bundle with the same start for both functions, wherever it stands and whatever it is called. Each of them has to pass every check that the chosen file has to pass before anything runs. And all of them have to tell the same story: one output for each function, one first difference, and one record of what an engine did where it agreed. If a file does not, the command ends with status 1. The reason names the file, the engine, the function, the place and both values. An engine that runs today is held against the rows of all these files.

A recorded conflict is another matter. The file that has it is in order, and what it says is that nobody knows what this input does. So the conflict stays on record, and the input stays in doubt under each of its names, with status 2, however well it goes today. The reason names the file and repeats the conflict. It does so even if no engine is at hand. And if nobody can tell which start a file is about, because a number is not written the way the tool writes it, or because an argument and its register do not fit each other, then it could be about this one. So the command stops with status 3.

An engine that was really skipped leaves a gap in its own file, and takes nothing away from the others. A file about another input says nothing about this one. None of these checks needs the processor, and none of them changes the evidence.

**Evidence.** Commit `2497464`. On `f344b72e`, 66 of 92 tests fail. Every test starts from genuine witnesses of `verify --native`. It puts the history together from copies of them, lists it as the tool would, makes the manifest fit, works out both starts from the files, and runs `aligncheck replay` on the chosen file with and without `--native`, each time as a new process. In 64 of the 66 the reviewed code says `reproduced`. In 26 of these a conflict is on record in another file. That is done for both functions, with another result from Unicorn or from the processor and with two runs that contradict each other, written down by a test or by the tool itself, in the first file or the last one of up to eleven, and with the same start in other words. In 38 the other file is not in order. It has one other bit in a saved return value, one of fifteen rows that no run can leave behind, or another story than the chosen file. Or `result.json` says something about it that it does not say itself, or nobody can tell which start it is about. Of the last two, one is about the reason that the command gives when nothing can run today. The other one is the script from the review, `tests/witness/check_sibling_replay.py`, byte for byte as it came.

The controls are `test_a5a_the_file_with_the_conflict_stays_in_doubt`, `test_a5a_another_input_is_confirmed_next_to_the_conflict`, `test_a5a_a_conflict_still_stands_against_a_claim_on_record`, `test_a5b_a_partial_record_changes_nothing`, `test_a5b_the_changed_file_itself_is_refused` and `test_a5b_a_wrong_row_about_another_input_changes_nothing`. The first five are the controls that the review lists.

    make review FINDING=A5

**Checked again.** The tool never writes two files about one start, because its search does not try an input twice. So only a bundle that somebody has put together can have them. Nothing that this branch publishes has a witness.
