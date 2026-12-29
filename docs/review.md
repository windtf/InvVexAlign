# The review of PRs 1 to 4

The review found nine faults, R1 to R9. This page says for each one what was wrong, what holds now, and which evidence there is. A finding has its section here once its repair is in this branch.

`make review` repeats the evidence. For each finding it unpacks two commits, the one that had the fault and one with the repair. It puts the tests of the second into the first, and runs them in both. [review.toml](review.toml) names the commits, the tests and the files that the old commit needs to run them. [review.json](review.json) keeps how each test ended on the old code, with its complaint. A *control* is a genuine case that has to pass on both sides. It shows that the others fail because of the finding, and not because they cannot run there.

Two things in the review are no faults, but questions. Their answers are elsewhere:

- *Which library fails, how, and when can the workaround go?* [exceptions.md](exceptions.md) has 56 rows, one for each place where we do not follow a library. Each has the smallest example, what a judge says, and the condition for deleting our own way. The counts of 128 and 132 missing operations, which did not agree, are gone: 112 of the 233 operations with a meaning of our own turned out to be needless. angr lacks 50 of the other 121, and `tests/test_operations.py` counts them.
- *What do the 16 rounds of `s351-gcc` measure?* They are [16 complete runs](../parity/README.md#the-16-runs-of-s351-gcc), one for each count from 0 to 15, and not rounds of a loop.

## R1: A changed label can hide an open question of a proof

**What was wrong.** Every question of a proof has a row in `obligations/index.json`. The row says what kind of question it is, and the checker decided by that word whether the claim of equivalence needs it. The word came from the bundle. So an open question about the results could be called a `rank`, which only matters for termination, and the bundle was accepted. The tool never wrote such a bundle. But the checker is there for bundles that somebody else wrote.

**What holds now.** The checker believes nothing that a bundle says about its own proof. From the block semantics, the contract, the graph and the facts it works out which questions there are, what each one is for, and which answer it needs. The index has to say exactly the same. Bitwuzla gets every question again, and the claims have to follow from the answers that it gives now. The report keeps two numbers apart: how many questions got the answer on record, and how many obligations hold.

A bundle can still be a flawless proof of an easier question. `aligncheck recheck FOLDER --case FILE` holds it against a case file from outside.

**Evidence.** Commit `d8ce332`. On `722acaf6` all pass. On `fe53001a`, 80 of 98 tests fail. In 57 of them the old checker accepts a bundle that it should refuse. In the others it stumbles over the changed row, or refuses it with a less exact reason. The kinds of question are all covered: `test_an_open_question_stays_open_whatever_it_is_called` takes every kind that the claim needs and calls it by every kind that it does not need, for both profiles. The controls are `test_the_real_proof_is_accepted` and `test_an_open_question_about_something_else_does_not_spoil_a_proof`. Two bundles that the old checker accepted are stored as `tests/accepted_once/relabelled-toy` and `relabelled-x86`. The second is about machine code: a function that returns one wrong bit.

    make review FINDING=R1

**Checked again.** Both proofs in `proofs/` are accepted, also with `--regenerate` and with their case files. They come from an older version of the tool and have one question less than today's, the one from R3. The checker asks it as well.

## R2: A distance outside 64 bits makes a wrong shortcut about memory look proved

**What was wrong.** To make a question about memory easier, the tool can put addresses into groups and say how far apart two of them are. Bitwuzla first proves that the groups are right, and then answers the easier question. The solver counts with 64 bits, so for it a distance of 0 to 2^64 is a distance of 0 to 0, and "outside of it" says nothing about the rest. The reader in Python counted without a limit, and for it this distance ruled out that two addresses are equal. So a load could miss the store right before it.

**What holds now.** There is one strict way to write such a shortcut down. A distance is a signed number of 64 bits, a range has a first and a last number and is not empty, and nothing else is read. The solver and the tool work out from the same numbers, modulo 2^64, which addresses can be equal.

**Evidence.** Commit `c3f6a69`. On `722acaf6` all pass. On `fe53001a`, 35 of 118 tests fail. In two the old checker accepts the bundle from the review, once for toy functions and once for machine code (`tests/accepted_once/gap-toy` and `gap-x86`). In 24 it takes a layout that has no meaning. The controls are `test_the_same_order_in_other_registers_is_a_proof` and `test_a_layout_is_still_used_where_it_helps`: a store and a load in the right order are still proved equal, for x86-64 and AArch64, and with a shortcut. `test_a_gap_means_the_same_to_both` compares the two readings for distances near every corner, and `test_two_unsat_parts_never_stand_for_a_satisfiable_question` does that for random questions about memory.

    make review FINDING=R2

**Checked again.** The two proofs in `proofs/` have no such shortcut. Proofs for the 59 comparisons do. None had been committed, and those that count will be made with the repaired code.

## R3: A contract without anything to compare is accepted

**What was wrong.** A contract could name no result and only memory that the caller does not see, or that nobody may write. Any two functions that keep to their memory are equal under it. The same goes for a buffer whose length an assumption fixes to 0.

**What holds now.** A contract needs a result, or a buffer that the caller sees and the function may write. The parser refuses any other. Where the length is an input, that is not enough, so every proof has one more question, `entry-output`: some allowed input has to leave a byte to compare. It needs the answer "sat". A buffer of length 0 is still a legal input, and the proof still covers it.

**Evidence.** Commit `5482b81`. On `722acaf6` all pass. On `fe53001a`, 19 of 22 tests fail. In six of them the old code proves or accepts something about nothing, and four of these are stored: `tests/accepted_once/empty-toy`, `empty-x86`, `zero-toy` and `zero-x86`. Seven ask the contract for something that it could not say before. The controls are `test_an_empty_buffer_stays_part_of_the_proof`, where a function goes wrong only for length 0 and is not proved, `test_a_result_is_enough_and_needs_no_question`, and `test_a_wrong_case_is_refused_with_a_useful_message[no output at all]`.

    make review FINDING=R3

**Checked again.** None of the 40 cases of this project and none of the 59 comparisons has such a contract. In the historical profile all of memory is compared.

## R4: A run without evidence counts, and its case is skipped

**What was wrong.** The runner kept a folder for each run, and later asked that folder what the run had shown. The answer came from logs, from a verdict and from a number, and all of them were in the folder. So a folder with two programs, a verdict and three lines of text was a proof. `make parity-paper` then left the case out as settled.

**What holds now.** A folder shows nothing by itself.

- Before the first run of a series, `parity/series.py` writes down what every run has to be: the comparison with its variant, contract, case file and programs, the source of the tool, the packages that read machine code, the solver, the limits, and the command word by word. A run has to agree with that record in every part. Whether the search was automatic follows from the case file, not from a remark.
- `parity/judge.py` checks the evidence again, in two new processes. One has no installed package. The other lifts both programs again, and runs the input of a difference on both. Both hold the evidence against the case file of this checkout, which has the hashes of the programs, and the solver answers every question again.
- `--pending`, `show` and the page with the results all ask this judge. A run that fails stays where it is as `invalid_evidence`, with the reason, and its case stays open. A check that cannot run makes a run `unchecked`, and a run that something cut off stays visible as `crashed`.
- A check is used a second time only for the same files, the same frozen record and the same rules. The check that comes in a packed run is never used. `make parity-recheck` unpacks every run and checks it afresh.

A forger who changes one thing also makes the rest fit: the manifest, the numbers in the logs, the record and the seal. The tests do that, too.

| What is changed in a genuine run | Before | Now |
| --- | --- | --- |
| no manifest | counted | "the evidence has no manifest" |
| no obligation, and zeros everywhere | counted | "the obligation entry-contract is missing" |
| no obligation, but the numbers of the genuine run | counted | "the obligation entry-contract is missing" |
| questions with the right names and answers that ask nothing | counted | "is not the query that the graph and invariants call for" |
| a claim left out, or marked as open | counted | "the claims in result.json are not the ones that follow from the answers in the index" |
| the record says that the search was assisted | counted | "the comparison is not the one that was frozen: assistance" |
| another solver program | counted | "the solver is not the one that was frozen: sha256" |
| another version of the solver in the evidence | counted | "the evidence names another solver, or other options for it" |
| ten times as long for each question, in the command and in the evidence | counted | "the command is not the one that was frozen" |
| another limit for the whole run | counted | "the run had another time limit than its budget" |
| the digest of another contract | counted | "the comparison is not the one that was frozen: contract / sha256" |
| an older version of the tool | did not count | "the tool is not the one that was frozen: source sha256" |

**Evidence.** Commit `6da4177`. On `c267ee13` all pass. On `6715c34d`, 13 of 15 tests fail. In each of them the old runner counts a case as settled that is not. One of them is the folder that the review describes, `test_the_record_of_the_review_settles_nothing`. The controls are `test_the_genuine_attempt_counts`, where the genuine run goes through the same hands and counts, and `test_a_forged_attempt_settles_nothing[an older tool]`, which the old runner got right. `tests/test_parity_candidate.py` covers the rest: 20 more ways in which files can be at odds, 19 changes in what the two checks report, two runs with contradictory answers, a missing solver, and a ledger that somebody wrote by hand.

    make review FINDING=R4

**Checked again.** No run had counted before, so no result is lost. The runs of the old runner are all trials, and none of them counts for today's judge.

## R5: A record of the authors' checker can agree with itself and answer another question

**What was wrong.** A run of the authors' checker counted if its records agreed with each other. So a copy with every record changed in the same way counted too, although it was about another theorem, or showed no proof at all.

**What holds now.** The program works out by itself what the run had to be: the contract with its digest, the command, the settings of the search, the files, the image, the budget and the name. It compares that with the request, with the command that GNU time measured, and with the process that was running. A log counts as a proof only if it shows one. `parity/success.py` follows the whole log. The alignment has to lead through both programs, every step needs an answer that still stands at the end, and the start and the end have to say what the theorem says.

| Change in a copy of the genuine record | Before | Now |
| --- | --- | --- |
| The proof is cut out, and the last line stays | counted | "the log says that the programs are equivalent, but it shows no finished proof" |
| The length is less than 1, in both copies of the command | counted | "the command is not the one that the contract calls for" |
| The digest belongs to another contract | counted | "the run was about another contract than the one of this comparison" |
| GNU time measured a command with a limit of three seconds | counted | "the command that was measured is not the one that was asked for" |

**Evidence.** Commit `8d7f667`. On `d3211a49` all pass. On `74224ece`, 17 of 57 tests fail. Sixteen of them show the fault, and one asks for a new command, `lost`, which records a launch that something outside cut off. The control is `test_the_real_run_counts`: the genuine run counts on both sides.

    make review FINDING=R5

**Judged again.** All 44 runs that have ended in the main series. The three proofs stay: `paper_example` with 128 steps, `strlen` with 1,056 and `aplas17` with 412, and each step has a yes from the solver. Of the archived logs of the TSVC pairs, 55 of 56 show a finished proof. The one without is the baseline of `s351`, which ran out of time.

Two more things changed on the way:

- A run that crashed close to its memory limit no longer counts as "out of memory". The record gives the signal and how much memory was in use. Only four runs say themselves that memory ran out.
- The seed that the tool drew stands beside the zero that it was asked for, which means "draw one".

**The old proof of `paper_example`.** It holds under the old contract, which keeps the buffer away from the image of the program. The theorem has no such condition: B = 0x601038 with N = 1 is one of its inputs. The report now says so, and counts no proof of the theorem for the tool as it was before this work.

## R6: A load from constant memory loses its alignment fault

**What was wrong.** The lifter reads constants from the file, so a formula has a number where the code has a load. The number came first, and the question whether the address is aligned was never asked. The review saw this in the source and with a compiler, but did not run it through the tool. It does lead to a wrong proof: the tool called a function with `movaps` from an odd address equivalent to one with `movups`. The processor stops the first and not the second.

**What holds now.** The address is checked first, and only if the load happens at all. An instruction for which VEX notes a fault must have had its address checked. Otherwise the function is refused.

**Evidence.** Commit `723783e`. On `722acaf6` all pass. On `fe53001a`, 23 of 86 tests fail. In eleven of them the old tool proves two functions equivalent although the processor stops at least one of them. `fixtures/src/constants.c` has 26 functions that load sixteen constant bytes: aligned or not, all zeros or not, with an address in the instruction, in a register or from an input, and behind a test. Each one also runs on the processor, and the signal, its address and the result have to agree with the lifted function. The controls are `test_an_aligned_constant_changes_nothing`, and `test_a_constant_load_ends_as_it_does_on_the_processor[aligned_zeros_0]` and `test_a_constant_load_ends_as_it_does_on_the_processor[any_zeros_1]`. The wrong proof is stored as `tests/accepted_once/fault-x86`. It holds for the semantics that it came with, so only `recheck --regenerate` can refuse it.

    make review FINDING=R6

**Checked again.** Both proofs in `proofs/` are accepted with `--regenerate`, so their semantics have not changed.

## R7: A fault on one side counts as a difference

**What was wrong.** Under the historical profile, a fault is one of the ways in which a function can end. So the tool said `DIFFERENT` if a fault stopped one function and not the other, or if each got another signal. Even a strict contract had this verdict. But the contract of this project asks for two programs that return normally, and for two outputs that a caller can compare. The list of conditions, `parity/acceptance.toml`, had shortened that rule until it was gone.

**What holds now.** Only two results can differ. An input with a fault on one side rules out a proof, and the verdict is `UNKNOWN`. The input is not lost. `fault.json` keeps it with both signals and the places in the code, `result.json` lists it as a finding, and `aligncheck replay` and `recheck` run it again on the machine code. The search goes on. If another input lets both functions return with two different results, the verdict is `DIFFERENT`, and the finding stands next to it. A finding never counts for a mutant that has to be told apart by its result. The conditions 9.1 and 9.2 now state the rule in full.

| On some input | Before | Now |
| --- | --- | --- |
| a fault stops one function, and the other returns | `DIFFERENT` | `UNKNOWN`, with a finding |
| each function gets another signal | `DIFFERENT` | `UNKNOWN`, with a finding |
| the same signal stops both | no obstacle | no obstacle |
| a fault stops one function, and the other has not ended in time | `UNKNOWN` | `UNKNOWN`, without a finding |
| both return, with two different results | `DIFFERENT` | `DIFFERENT` |

**Evidence.** Commit `2b9438b`. On `58b73f43` all pass. On `6879945b`, 18 of 33 tests fail. Nine of them show the old verdict: `test_a_fault_on_one_side_decides_nothing` has eight pairs, for misaligned operands, divisions, a loop, and an AArch64 function that no address can stop, and one more is about a strict contract. Eight ask for the finding. In the last one the old checker accepts a bundle that calls such a pair different. It is stored as `tests/accepted_once/signal-x86`. The controls are `test_they_end_alike`, nine pairs that both end with the same signal or not at all, `test_a_run_without_an_end_is_no_difference_to_a_fault`, and `test_a_fault_hides_no_difference_on_another_input[the bytes after those]` and `test_a_fault_hides_no_difference_on_another_input[the remainder]`, where two results differ.

    make review FINDING=R7

**Checked again.** PR 4's checker accepts the two runs that PR 3 has on record. The wrong-lane version of `s000` has two results that differ, and no fault.

## R8: A run on the processor has no list of its loads and stores

**What was wrong.** A `DIFFERENT` verdict needs a run of each function that has nothing to do with the lifter. Unicorn reports every load and store, and the tool compared them with the lifted code. The processor only showed the registers and the memory at the end. So with `--native` as the only witness, nobody noticed a load whose value is not used, a store that is undone later, or a load that is wider than it should be.

**What holds now.** The function runs on the processor a second time, one instruction at a time. Before each instruction the kernel hands over the registers, and Capstone says which places in memory the instruction uses. Together they give the address, the size, the direction and the order of each access. Nothing of this comes from the lifter. Then the debug registers of the processor have their say. They watch the first and the last byte of each access, which have to be touched, and the bytes on both sides of it, which must not. In another run they only look for stores, so nobody can call a store a load. The list is held against the contract, the image and the lifted code, and goes into the evidence.

If the processor contradicts the list, or cannot be asked, there is no list. The result of the run still counts, as before. But the evidence says for each side that this is open, and so do `verify`, `recheck` and `replay`. This is how it goes for AArch64 code in QEMU. A list that was altered later is refused as soon as the function runs again.

One thing stays unseen: a store that also loads what it is about to replace.

**Evidence.** Commit `6e378a2`. On `b49470e3` all pass. On `fe53001a`, 10 of 16 tests fail. `fixtures/src/unseen.c` has a function that reads beyond its word, one that writes there and puts the old value back, and one that loads twice as much as it should. The tests make the lifter overlook this: it takes each of them for a function that only loads the word. In three tests the old tool calls such a pair `DIFFERENT` on the word of the processor alone, although its account of one program is wrong. Now the verdict is `UNKNOWN`. The controls are `test_functions_that_are_read_right_are_confirmed`, and `test_what_the_lifter_overlooked_is_noticed[reads_beyond-unicorn]`, `test_what_the_lifter_overlooked_is_noticed[writes_and_restores-unicorn]` and `test_what_the_lifter_overlooked_is_noticed[loads_twice_as_much-unicorn]`, because Unicorn always noticed.

    make review FINDING=R8

**Checked again.** `tests/test_tracing.py` has lists that were worked out by hand for 32 instructions, five of them with AVX. It also runs all 1,684 examples for x86-64, and each list is the one of the lifted code. When somebody gets the width, the place or the direction of an access wrong, the processor contradicts. It did so once without being asked: Capstone calls `stmxcsr` a load.

## R8-AVX: Nobody checks what code with AVX loads and stores

**What was wrong.** R8 began in PR 2, which does not read AVX. PR 4 does, and there the gap is wider. Unicorn does not know AVX. It takes these instructions for older ones without a word, so the tool has to keep it away from such code. Then the processor is the only witness, and its runs had no list of loads and stores. There was a smaller fault next to it. The tool asked the lifted code whether a function uses AVX, and not the machine code. A lifter that calls `vmovd` by another name would have sent Unicorn into code that it misreads.

**What holds now.** The step-by-step run from R8 also follows AVX, and the debug registers watch a load of 32 bytes like any other. It follows a function that the contract compares before it returns, and it follows a run up to the fault that ends it. A division has loaded its divisor when it finds out that there is no result. The processor says nothing about an instruction that it did not complete, so the record names this load as not confirmed. Unicorn's engine decodes the code that it has just run, and steps aside if an instruction of AVX is among it.

**Evidence.** Commits `5530e02` and `3551463`. Today all pass. On `93356de1`, 6 of 8 tests fail. `fixtures/src/unseen.c` has a function that loads 32 bytes with AVX where a word would do, and the tests make the lifter overlook that. In one test the old tool calls such a pair `DIFFERENT` on the word of the processor alone, although its account of one program is wrong. In two the replay does not notice the load, under either profile. In one Unicorn runs code with AVX as if it knew it. The other two ask for the list in the evidence, for a pair with AVX and for a division by zero. The control is `test_functions_that_are_read_right_are_confirmed`.

    make review FINDING=R8-AVX

**Checked again.** `tests/test_tracing.py` now runs all 3,761 x86-64 examples that PR 4 accepts, 1,434 of them with AVX, and each list is the one of the lifted code. It does the same for divisions without a result.

## R9: A result in one byte gives up the whole register

**What was wrong.** A caller expects `rbx` back as it was. If a case put a result of 8 bits into `bl`, nobody checked `rbx` any more. The 56 bits above the result had lost their protection, and nothing said so. A function that returns the right byte there and puts zeros into the rest was proved right, under the strict contract.

**What holds now.** A result takes its own bits and no others. The rest of the register stays on the list of what the function has to preserve, and the proof has a line for it, such as "R preserves bits 8 to 63 of rbx". Runs on the processor and in the emulator compare these bits as well. A result that is as wide as the register leaves nothing to preserve. Then the case has to name the register in `clobbers`, or it is refused. It can do the same for a smaller result, and gives up the whole register that way, in words that everybody can see. Each exception stands among the assumptions of the verdict.

An exception makes a claim weaker, so no comparison with one gets credit. `parity/series.py` writes down for each comparison what its functions may change against their calling convention. For all 59 and their variants that is nothing.

| Right function | Before | Now |
| --- | --- | --- |
| `movb %dil, %bl`: only the byte changes | `EQUIVALENT` | `EQUIVALENT` |
| `movzbl %dil, %ebx`: the same byte, and zeros above it | `EQUIVALENT` | `UNKNOWN`: cannot show that R preserves bits 8 to 63 of rbx |
| the same with `clobbers = ["rbx"]` | `EQUIVALENT` | `EQUIVALENT`, and the assumptions say that R may change rbx |
| a result of 64 bits in `rbx`, without `clobbers` | accepted | refused |

**Evidence.** Commit `89ceddc`. Today all pass. On `6879945b`, 14 of 19 tests fail. In three of them the old tool proves a function right that spoils the rest of `rbx`, of `x19` or of `d8`. AArch64 is there because its calling convention protects the lower half of a vector register, so `s8` is a part of something, too. In another the old checker accepts such a proof. It is stored as `tests/accepted_once/waived-x86`. In two a run on a processor and one in the emulator overlook the spoilt bits. The controls are `test_a_byte_as_the_result_does_not_give_up_its_register[al]`, which is the case from the review with the result in `al`, and four pairs that are equal before and after: `test_equal_functions_are_proved[a byte in rbx, and the rest as it was]`, `test_equal_functions_are_proved[a byte in rbx, which is given up]`, `test_equal_functions_are_proved[a word in x19, and the rest as it was]` and `test_equal_functions_are_proved[a word in v8, and the rest as it was]`.

    make review FINDING=R9

**Checked again.** None of the case files in `cases` and `parity/cases` has a result in such a register or a line `clobbers`, so their claims are the same as before.

## MOVSS: A move between two registers changes more than the processor does

**What was wrong.** Between two registers, `movss` can also have the encoding of a store. Compilers do not write it. The processor changes the lowest of four numbers either way. VEX takes the other three from register 0 if the encoding is that of a store. The review knew this from PR 4 and asked for the repair here. `movups` and `movdqu` have the same trouble: VEX clears the upper half of the YMM register, and the processor leaves it alone.

**What holds now.** The lifter keeps only the bytes that the instruction changes. The fourth such move, `movq`, is refused, because VEX does not know its encoding.

**Evidence.** Commit `65a690f`. On `722acaf6` all pass. On `fe53001a`, 3 of 6 tests fail. In one the old tool proves a function equivalent to one that returns another number. That proof is stored as `tests/accepted_once/movss-x86`. The controls are the same two tests for the encoding that compilers write, `test_movss_between_registers_keeps_the_upper_lanes[merge_like_a_load]` and `test_the_answer_of_the_wrong_reading_is_a_difference[merge_like_a_load]`. Eight new samples run on the processor and in Unicorn, one for each move that can have such an encoding, and a ninth shows the refusal.

    make review FINDING=MOVSS

**Checked again.** Both proofs in `proofs/` are accepted with `--regenerate`. None of the functions in the 59 comparisons has a move with this encoding.
