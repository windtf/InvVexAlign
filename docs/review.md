# The reviews of PRs 1 to 5

The first review found nine faults, R1 to R9, and the second one found three more, R10 to R12. The third one found three records that were believed too easily, and calls them A, B and C. A follow-up found two more ways past the repair of A. They belong to row A5 of that review, so this page calls them A5. It says for each one what was wrong, what holds now, and which evidence there is. A finding has its section here once its repair is in this branch. The second review also speaks of what PR 4 adds, such as AVX, signals and packed files on another branch. So R10, R11 and R12 have a second section each, `R10-M4` to `R12-M4`, and there the old commit is the PR 4 that was reviewed. `B-CLAIM` is in no review. It turned up when we looked in PR 4 for more faults like B. `IDENTITY` and `PRESERVE` come from the two reviews of PR 5, and they are about the runs of the authors' checker. The last four are in no review either. `PRESERVE-OWN` is what turned up when we looked for `PRESERVE` in the rest of the code. `OWN-CODE` and `MADE-UP` showed when thousands of small programs went through both checks for the first time. `STRAY` came out of the search for more of that kind, with tens of thousands of single instructions that no compiler writes. With each of these three, the tool could give a wrong verdict.

`make review` repeats the evidence. For each finding it unpacks two commits, the one that had the fault and one with the repair. It puts the tests of the second into the first, and runs them in both. [review.toml](review.toml) names the commits, the tests and the files that the old commit needs to run them. [review.json](review.json) keeps how each test ended on the old code, with its complaint. A *control* is a genuine case that has to pass on both sides. It shows that the others fail because of the finding, and not because they cannot run there. For each test and each parameter, `runs/review/` then says what was changed and what was not, what each side did, what was expected, and which control goes with it.

Three of the old commits, `fe53001a`, `b49470e3` and `722acaf6`, need Python 3.13, because one line of their search calls `itertools.batched` with an argument that Python 3.12 does not know. The project promises 3.12, so that was a fault of its own. Commit `3a70b34` repairs it. So that `make review` can still show the old faults with Python 3.12, it adds one file with this function to the unpacked source. It changes no file of these commits, and the rows name the file with its digest.

Two things in the review are no faults, but questions. Their answers are elsewhere:

- *Which library fails, how, and when can the workaround go?* [exceptions.md](exceptions.md) has 63 rows, one for each place where we do not follow a library. Each has the smallest example, what a judge says, and the condition for deleting our own way. The counts of 128 and 132 missing operations, which did not agree, are gone: 112 of the 233 operations with a meaning of our own turned out to be needless. angr lacks 50 of the other 121, and `tests/test_operations.py` counts them.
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

If the processor cannot be asked, there is no list. The result of the run still counts, as before. But the evidence says for each side that this is open, and so do `verify`, `recheck` and `replay`. This is how it goes for AArch64 code in QEMU. If the processor contradicts the list, the input confirms nothing. That was different at first, and it is the subject of R11. A list that was altered later is refused as soon as the function runs again.

One thing stays unseen: a store that also loads what it is about to replace.

**Evidence.** Commit `6e378a2`. On `b49470e3` all pass. On `fe53001a`, 10 of 16 tests fail. `fixtures/src/unseen.c` has a function that reads beyond its word, one that writes there and puts the old value back, and one that loads twice as much as it should. The tests make the lifter overlook this: it takes each of them for a function that only loads the word. In three tests the old tool calls such a pair `DIFFERENT` on the word of the processor alone, although its account of one program is wrong. Now the verdict is `UNKNOWN`. The controls are `test_functions_that_are_read_right_are_confirmed`, and `test_what_the_lifter_overlooked_is_noticed[reads_beyond-unicorn]`, `test_what_the_lifter_overlooked_is_noticed[writes_and_restores-unicorn]` and `test_what_the_lifter_overlooked_is_noticed[loads_twice_as_much-unicorn]`, because Unicorn always noticed.

    make review FINDING=R8

**Checked again.** `tests/test_tracing.py` has lists that were worked out by hand for 32 instructions, five of them with AVX. It also runs all 1,684 examples for x86-64, and each list is the one of the lifted code. When somebody gets the width, the place or the direction of an access wrong, the processor contradicts. It did so once without being asked: Capstone calls `stmxcsr` a load.

## R8-AVX: Nobody checks what code with AVX loads and stores

**What was wrong.** R8 began in PR 2, which does not read AVX. PR 4 does, and there the gap is wider. Unicorn does not know AVX. It takes these instructions for older ones without a word, so the tool has to keep it away from such code. Then the processor is the only witness, and its runs had no list of loads and stores. There was a smaller fault next to it. The tool asked the lifted code whether a function uses AVX, and not the machine code. A lifter that calls `vmovd` by another name would have sent Unicorn into code that it misreads.

**What holds now.** The step-by-step run from R8 also follows AVX, and the debug registers watch a load of 32 bytes like any other. It follows a function that the contract compares before it returns, and it follows a run up to the fault that ends it. A division has loaded its divisor when it finds out that there is no result. The processor says nothing about an instruction that it did not complete, so the record names this load as not confirmed. Unicorn's engine decodes the code that it has just run, and steps aside if an instruction of AVX is among it.

**Evidence.** Commits `5530e02` and `3551463`. On `3e15b67d` all pass. On `93356de1`, 6 of 8 tests fail. `fixtures/src/unseen.c` has a function that loads 32 bytes with AVX where a word would do, and the tests make the lifter overlook that. In one test the old tool calls such a pair `DIFFERENT` on the word of the processor alone, although its account of one program is wrong. In two the replay does not notice the load, under either profile. In one Unicorn runs code with AVX as if it knew it. The other two ask for the list in the evidence, for a pair with AVX and for a division by zero. The control is `test_functions_that_are_read_right_are_confirmed`.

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

**Evidence.** Commit `89ceddc`. On `3e15b67d` all pass. On `6879945b`, 14 of 19 tests fail. In three of them the old tool proves a function right that spoils the rest of `rbx`, of `x19` or of `d8`. AArch64 is there because its calling convention protects the lower half of a vector register, so `s8` is a part of something, too. In another the old checker accepts such a proof. It is stored as `tests/accepted_once/waived-x86`. In two a run on a processor and one in the emulator overlook the spoilt bits. The controls are `test_a_byte_as_the_result_does_not_give_up_its_register[al]`, which is the case from the review with the result in `al`, and four pairs that are equal before and after: `test_equal_functions_are_proved[a byte in rbx, and the rest as it was]`, `test_equal_functions_are_proved[a byte in rbx, which is given up]`, `test_equal_functions_are_proved[a word in x19, and the rest as it was]` and `test_equal_functions_are_proved[a word in v8, and the rest as it was]`.

    make review FINDING=R9

**Checked again.** None of the case files in `cases` and `parity/cases` has a result in such a register or a line `clobbers`, so their claims are the same as before.

## MOVSS: A move between two registers changes more than the processor does

**What was wrong.** Between two registers, `movss` can also have the encoding of a store. Compilers do not write it. The processor changes the lowest of four numbers either way. VEX takes the other three from register 0 if the encoding is that of a store. The review knew this from PR 4 and asked for the repair here. `movups` and `movdqu` have the same trouble: VEX clears the upper half of the YMM register, and the processor leaves it alone.

**What holds now.** The lifter keeps only the bytes that the instruction changes. The fourth such move, `movq`, is refused, because VEX does not know its encoding.

**Evidence.** Commit `65a690f`. On `722acaf6` all pass. On `fe53001a`, 3 of 6 tests fail. In one the old tool proves a function equivalent to one that returns another number. That proof is stored as `tests/accepted_once/movss-x86`. The controls are the same two tests for the encoding that compilers write, `test_movss_between_registers_keeps_the_upper_lanes[merge_like_a_load]` and `test_the_answer_of_the_wrong_reading_is_a_difference[merge_like_a_load]`. Eight new samples run on the processor and in Unicorn, one for each move that can have such an encoding, and a ninth shows the refusal.

    make review FINDING=MOVSS

**Checked again.** Both proofs in `proofs/` are accepted with `--regenerate`. None of the functions in the 59 comparisons has a move with this encoding.

## R10: A proof without an alignment is accepted

**What was wrong.** A proof is an induction over a graph that leads both functions from their start to their end. The checker looked at the graph only if it had an edge. So an empty graph passed, and the only questions left were whether the contract allows any input and how the functions can end. The solver answers them correctly, but the answers say nothing about what the functions compute. Somebody could take the evidence for two functions that differ, empty its graph, and get `ACCEPTED: EQUIVALENT` from both kinds of recheck. The tool never wrote such a bundle, because without a graph that fits its answer is `UNKNOWN`. But the code that writes a bundle would not have objected.

**What holds now.** No claim holds without a graph that leaves the start of both functions. One place decides this, `Proof.structure` in `outcome.py`. It looks at the graph itself, and the search, the writer and the checker all ask it. A check of the graph that nobody has made counts as one that failed. The writer works out from the graph which questions need an answer, so a list of answers that is too short is no proof either. And the nodes that a bundle names have to follow from the paths of its edges.

A run that ended without a graph keeps its verdict. It found a difference, or no alignment that fits, so it has nothing to prove. Its evidence is still accepted for what it is.

**Evidence.** Commit `c2f69e0`. On `b56f3b99` all pass. On `b49470e3`, 31 of 65 tests fail. On `61b8c05b`, 31 of 65 tests fail, the same ones. In 18 of them the old checker accepts a bundle without a graph: nine bundles, each checked from its files alone and with the programs lifted again. They are about functions with loops, functions that differ in one bit, and functions that are the same, in both profiles and in both versions of the evidence. `tests/unaligned/make.py` made them, with the questions and answers that go with an empty graph and with a manifest that fits. In eleven tests the old writer calls something a proof whose graph is missing, has no beginning, was never checked, or has questions that nobody asked. One is the script from the review, `tests/unaligned/check_empty_alignment.py`, byte for byte as it came. And one asks which graphs have a beginning: neither a node with the right name nor an edge back to the start is one.

The controls are `test_r10_1_the_reviewers_script[equal]` and `test_r10_1_the_reviewers_script[unequal]`, `test_r10_3_a_way_on_that_the_graph_leaves_out_is_found`, `test_r10_5_the_writer_turns_down_what_is_no_proof[second-same-whole-a finished proof]` and the same for `test_r10_5_the_writer_turns_down_what_is_no_proof[second-loops-whole-a finished proof]` and `test_r10_5_the_writer_turns_down_what_is_no_proof[second-loops-historical-whole-a finished proof]`, `test_r10_6_an_intact_proof_is_accepted`, `test_r10_6_the_first_two_proofs_still_hold`, `test_r10_6_an_open_claim_about_termination_stays_open` and `test_r10_6_a_run_without_a_graph_keeps_its_verdict`. Four tests show no fault of the old code: it already refused a graph that has edges, but none from the start.

    make review FINDING=R10

**Checked again.** Both proofs in `proofs/` have a graph, and are accepted in both ways.

## R11: Two runs on the processor that contradict each other confirm a difference

**What was wrong.** For one input a function runs on the processor at full speed first. Then it runs again while the debug registers watch its accesses, as often as it takes to ask about all of them. If a watched run did not agree with the first one, the tool took this for a list that it could not get. It dropped the list, called it open, and let the result of the first run confirm the difference. But a contradiction is not a gap. One of the two observations is wrong, and nobody knows which.

**What holds now.** The tool compares the runs with each other: how each one ended, every register, every byte of memory, the instructions and their accesses. If two of them do not agree, that is a *conflict*. It names the function, both runs and the first thing that differs. An input with a conflict confirms nothing, whatever other engines say, and nobody tries the same input again until it goes well. The tool goes on with the next input. If that one shows a difference without a conflict, the verdict is `DIFFERENT` and names that input. The first one stays on record as `unconfirmed-1.json`, and `verify`, `recheck` and `replay` all tell about it. If there is no such input, the verdict is `UNKNOWN`.

The same goes for evidence. A replay that meets a contradiction withdraws the confirmation, and a saved difference with a conflict in its own record is refused. If the processor cannot be watched at all, the list is still only open, as R8 says.

**Evidence.** Commit `b5beefb`. On `b56f3b99` all pass. On `b49470e3`, 50 of 56 tests fail. On `61b8c05b`, 50 of 56 tests fail, the same ones. The fault is always the same: right after a genuine run on the processor, before anybody has compared it, a test changes one thing that this run saw. The programs, the solver, the case and the other runs stay as they are. In eighteen tests a watched run returns another number. The other engines still see the true difference, in every order, and still the old tool calls the functions different. In twenty tests the runs differ in something else: a byte in memory, a signal instead of a return, an instruction, or an access that the debug registers deny. In seven a saved or fresh conflict does not keep the old checker from saying `ACCEPTED: DIFFERENT`, and in five nothing is left of an input that was in doubt.

The controls are `test_r11_1_a_real_difference_is_confirmed`, `test_r11_1_the_command_calls_it_different`, `test_r11_1_functions_that_are_equal_show_no_difference`, `test_r11_4_without_a_trace_the_evidence_stays_open` and `test_r11_5_the_genuine_evidence_is_confirmed_again`.

    make review FINDING=R11

**Checked again.** Nothing that was published rests on a run on the processor, because the runs for the 59 comparisons do not ask for one.

## R12: Collecting can lose runs, and a check of nothing passes

**What was wrong.** `candidate.py collect` wrote the ledger of a series from the runs in the work folder of this machine. A fresh clone has none, so the command replaced the published ledger with an empty one and said nothing. With some of the runs there, it dropped the rest: failures, second attempts, and answers that contradict each other. Then `candidate.py check` unpacked the runs that were left, judged them, and compared the result with the ledger. Nothing agrees with nothing, so it said that every attempt had been judged afresh, with 0 problems. Meanwhile the report believed the ledger, even about a run whose packed file was gone, and `run --pending` believed the work folder. So the two could disagree about what was settled.

**What holds now.** A run cannot get lost without a trace.

- Each run is in two records that `collect` never rewrites. It gets a line in a log before it starts. And once it is published, a pinned inventory has its outcome, the digest of its packed file, and the commit that has this file. The two series that were published before, `m3` and `m3b`, have an inventory as well.
- `collect` only adds runs. If one is gone, or if one name stands for two different runs, it says which one and leaves the ledger alone.
- `check` wants every run in the inventory and an answer to every comparison that the series was asked. It names what is missing or different, and fails. Before that it prints the digests of the records that it goes by, so a reader can compare them with a list of their own.
- One function decides which runs count: `standing` in `parity/candidate.py`. The report, the score, `--pending` and the Make commands ask it. The scripts that judge, keep and count the runs belong to the rules, so a change in one of them calls for a new check.
- `plan.toml` names the current series. If the tool, a limit, a contract or a program is another one than the series was frozen for, none of its runs counts. A new series begins, and a run for the old one is refused. Before, such a run became a trial, which nothing reports.
- The version that checks a run can be a later one than the version that made it. The record of such a check names both, and nothing old is rewritten. The run still counts only for the version that made it. The next check wants every word and every number in the record to come out again. The report believed such a record at first. That was finding [B](#b-a-saved-answer-earns-credit-and-keeps-a-comparison-from-running) of the next review.

The page about [the comparisons](../parity/README.md#no-run-gets-lost) describes the records and the commands.

**Five more gaps of this kind.** The review does not name them. They came to light when the first repair was put to the test, and each has tests of its own.

- The next check compared only the verdict with the record of the last one. So a record could add a claim, such as memory safety, or change a number, and the report repeated it (`2267796`).
- Somebody changes the tool, checks the old runs with the new version, and accepts them. Then the report counted them for the new version, which had not run anything (`5a27e04`).
- When the packed file of a run was damaged, its answer no longer stood against a contrary one, so the other run settled the comparison (`21b1531`).
- A series that nobody had published was on no list, so its runs could be left out without a word (`21b1531`).
- A packed file that no record knows went unnoticed (`21b1531`).

**Evidence.** Commits `809f8f4`, `2267796`, `5a27e04` and `21b1531`. On `b56f3b99` all pass. On `61b8c05b`, 31 of 49 tests fail. Every test runs the real commands in a clone that is thrown away afterwards. Most use a series of four genuine runs: a proof with an earlier run that was out of time, and the same difference twice. Some use the published series `m3b`.

| Row of the review | What happens in the clone | Before | Now |
| --- | --- | --- | --- |
| R12.1 | `collect` in a clone without any run of its own, then `check`, also with `make parity-recheck` | an empty ledger, and "0 problems" | the ledger stays, and every run is judged |
| R12.2 | only some of the runs are on this machine, or a new one is there as well | the others are gone from the ledger | nothing is gone, and the new run is added once |
| R12.2 | a run for a series of an older version of the tool | it starts, and becomes a trial | refused |
| R12.3 | all runs, one comparison, or one failed run are taken off every list, and all digests fit again | "0 problems" | the check names each run that is gone |
| R12.4 | another variant takes the place of a run, a row is there twice, or one name stands for two different runs | "0 problems" | refused, with the name |
| R12.5 | a packed file is gone, and nobody can get it | the report counts the run | no credit until the file is back |
| R12.5 | `collect`, `publish` or the runner is killed halfway | the published runs are gone | nothing is gone, and the next try goes on |
| R12.6 | a new run contradicts the published one, in both orders of reading | the published one is gone | neither counts, the check fails, and both say which two runs |
| R12.7 | the report, the plan and the programs that really start are compared | the plan runs again what the report counts | all three agree |
| R12.7 | a program changes, or the code that collects and counts | the report still counts the old runs | no old run counts |
| R12.8 | a series with two comparisons is asked for the twenty public ones | "0 problems" | the check names the nineteen that are missing |
| R12.8 | the record of the last check claims more than the evidence shows, or another number | there was no such record | the next check names the difference, and fails |
| R12.9 | a genuine run gets the evidence of R10 or R11, and everything around it fits | "0 problems" | turned down for exactly this defect, and its comparison is open |

The controls are `test_r12_1_the_published_series_is_the_reviewed_one`, `test_r12_4_the_same_bytes_are_one_run`, `test_r12_5_the_genuine_file_brings_the_credit_back`, `test_r12_6_the_first_run_that_counts_is_the_answer`, `test_r12_7_a_cold_run_is_always_possible`, `test_r12_8_a_run_without_an_answer_is_no_proof`, and `test_r12_9_a_complete_series_holds_in_a_fresh_checkout`, which runs for both series.

Ten tests show no fault of the old code. It already refused a record with the same key twice and noticed a damaged packed file. And it noticed a change of the judge, the source of the tool, a limit, a contract, and a digest in the ledger. The other two are about records of a check by a later version, which the old code did not have. Two more tests fail there, but not for a fault that it had: `test_r12_5_publishing_is_cut_off`, because the old code had no such command, and `test_r12_7_a_new_check_does_not_make_old_runs_current`, because the old code could not check the runs of an earlier version at all. The second one shows a gap that this repair had opened itself. `5a27e04` closed it.

The last three of the five gaps have their tests in `tests/test_parity_candidate.py` and `tests/test_parity_history.py`, because they need no clone.

`test_r12_6_contrary_answers_settle_nothing` is synthetic: it replaces the answer of the judge about one run, because a sound tool never gives two contrary answers about one pair of programs. No score counts a run from these tests.

    make review FINDING=R12

## R10-M4: A proof without an alignment is accepted, also in the newer evidence

**What was wrong.** The PR 4 that was reviewed checks a graph like the PRs before it, so an empty one passes there as well. It also has more to be wrong about. Its evidence has a third format, its functions may use AVX, and under a historical contract a function may end with a signal. `68883db1` itself wrote the fifteen bundles in `tests/unaligned/third-*`. Eight of them have no graph, and it calls all eight equivalent, with every claim proved. Three of the eight are about functions that differ: in one bit, in a number that comes out of code with AVX, and in what a division by zero does.

**What holds now.** The repair is the one of PR 2, and a merge brought it here. Nothing in it depends on the format: every version of the evidence goes through the same question about the graph.

The evidence has a fourth format now, because of R11. A verdict of `DIFFERENT` or `UNKNOWN` always says whether a run left an input in doubt, and the checker refuses a bundle that says nothing about it. So nobody can hide such an input by leaving out a line. For a run of the present version, the judge refuses evidence in an older format, which would not have to say it.

**Evidence.** The merge `54c8177`. On `3e15b67d` all pass. On `68883db1`, 72 of 132 tests fail. In 53 of them the old checker accepts a bundle without a graph. There are nineteen such bundles, in all three formats that it knows. It accepts each from its files alone, and all but one also with the programs lifted again. Two of the nineteen are about a comparison of the paper, `s000-gcc`, whose graph was taken out. In seventeen tests the old writer calls something a proof whose graph is missing, has no beginning, was never checked, or has questions that nobody asked. One is the script from the review, byte for byte as it came, and one asks which graphs have a beginning. Six tests show no fault of the old code: it already refused a graph that has edges, but none from the start.

The controls are `test_r10_1_the_reviewers_script[equal]` and `test_r10_1_the_reviewers_script[unequal]`, `test_r10_3_a_way_on_that_the_graph_leaves_out_is_found`, `test_r10_5_the_writer_turns_down_what_is_no_proof[second-same-whole-a finished proof]` and the same for four more finished proofs (`test_r10_5_the_writer_turns_down_what_is_no_proof[second-loops-whole-a finished proof]`, `test_r10_5_the_writer_turns_down_what_is_no_proof[second-loops-historical-whole-a finished proof]`, `test_r10_5_the_writer_turns_down_what_is_no_proof[third-signals-same-historical-whole-a finished proof]` and `test_r10_5_the_writer_turns_down_what_is_no_proof[third-avx-same-whole-a finished proof]`), `test_r10_6_an_intact_proof_is_accepted`, `test_r10_6_the_first_two_proofs_still_hold`, `test_r10_6_an_open_claim_about_termination_stays_open` and `test_r10_6_a_run_without_a_graph_keeps_its_verdict`.

    make review FINDING=R10-M4

**Checked again.** All 61 published proofs of the series `m4` have a graph that leads from the start to the end, and both checks accept them. The same goes for the 61 proofs of each of the two later series, `m4b` and `m4c`. No published result rests on an empty graph.

## R11-M4: Contrary runs on the processor confirm a difference, also with AVX and with signals

**What was wrong.** Unicorn cannot run AVX. So for such code the processor is the only witness, and two of its runs that contradict each other are all that there is. The PR 4 that was reviewed took the first of them and called the functions different. And a function can stop with a signal here. If the first run stopped and the watched one returned, that was no question either.

**What holds now.** A conflict on the only witness leaves the input in doubt. The verdict rests on another input, or it is `UNKNOWN`. A signal counts as a result of a run like any other, so a run that stops and one that returns are a conflict. The same goes for two different signals, for two places in the code, and for the upper half of a vector register. An input that shows a fault on one side only has the same rules. Its file `fault.json` proves nothing, and it says so when the runs contradict each other.

**Evidence.** The merge `54c8177`. On `3e15b67d` all pass. On `68883db1`, 70 of 79 tests fail. Fifty of them are the tests of PR 2, and fail as they do there. The other twenty are new here. In ten, the watched run of a function with AVX returns another number, on either side and in every order of the engines, and the old tool confirms the difference all the same. In two, only the upper half of a vector register is not the same. In three, the first run stops with a signal, and the watched one returns, gets another signal, or stops at another place. In four, another input shows the same without a conflict, and the old tool still rests its answer on the input that its own runs contradict: twice for a difference with AVX, and twice for a fault on one side. And one asks that a verdict say which inputs stayed in doubt.

The controls are `test_r11_1_a_real_difference_is_confirmed`, `test_r11_1_the_command_calls_it_different`, `test_r11_1_functions_that_are_equal_show_no_difference`, `test_r11_4_without_a_trace_the_evidence_stays_open`, `test_r11_5_the_genuine_evidence_is_confirmed_again`, and three for what is new: `test_r11_6_a_difference_with_avx_is_confirmed_by_the_processor_alone`, `test_r11_1_equal_functions_with_avx_show_no_difference` and `test_r11_1_a_fault_on_one_side_is_confirmed`.

    make review FINDING=R11-M4

**Checked again.** Unicorn confirmed the three published differences of the series `m4` on both sides, and still does. The same goes for the three of `m4b` and the three of `m4c`. None rests on the processor.

## R12-M4: Collecting can lose the 64 runs, and nobody needs their packed files

**What was wrong.** What R12 says about the two runs of `m3b` went for the 64 runs of `m4` as well. In a fresh clone `collect` replaced 64 rows by none, and `check` had no problem with that. One thing comes on top. The packed files of `m4` are 55 MB, so they are on a branch of their own, and no checkout has them. The report still counted every run.

**What holds now.** The inventory `parity/published/m4.json` names the branch, its commit and the digest of each file, and `frozen.json` has the digest of the inventory. `check` gets the commit from the branch, also if the branch went on since then. It takes a file only with the digest on record. Without the files no run counts, and the report says for each one why. Some claims of `m4` are open, such as the memory safety of `s122-llvm`. They stay open through every step, and a record that says more is turned down.

A check of the runs of PR 3 needed one repair more. The lifter of PR 4 cuts code into fewer blocks than the one of PR 3, and evidence names blocks. So the check from the programs turned down the genuine runs of `m3b`, which the check without packages accepted. Now a check begins a block wherever the saved function has one. It still lifts both programs itself, and compares every formula.

**Evidence.** The merge `54c8177`, and `e0cfb44` for the runs of PR 3. On `3e15b67d` all pass. On `68883db1`, 41 of 58 tests fail. Fifty of the tests are those of PR 3, one of them for a second series as well. The other eight are about `m4` itself, with its real ledger and its real branch.

| Row of the review | What happens in the clone | Before | Now |
| --- | --- | --- | --- |
| R12.1 | `collect` for `m4` in a clone without any run of its own | no row is left of 64 | all 64 rows are there, and `check` judges each |
| R12.1 | `collect` for `m3b`, a series of an earlier version | it writes an empty ledger for another series, `trial`, and ends with status 0 | it leaves both alone |
| R12.5 | the packed files are on the branch, and the branch cannot be reached | the report counts all 64 | no run counts, and the report says why |
| R12.5 | the branch has the files, and maybe a later commit as well | the check knew no commit, only the branch | it takes the commit in the inventory, and compares each digest |
| R12.5 | one bit of a packed file changes on the branch, and maybe the inventory and its pin fit that | there was no inventory | refused, with the name of the run |
| R12.8 | the record of a check says that the memory safety of `s122-llvm` is proved | there was no such record | the next check names the claim, and fails |

The fifty tests of PR 3 run here with the tool of this branch and with evidence in its format, also those that plant the faults of R10 and R11 into a genuine run.

The controls are `test_r12_1_the_published_files_are_the_reviewed_ones`, `test_r12_4_the_same_bytes_are_one_run`, `test_r12_5_the_genuine_file_brings_the_credit_back`, `test_r12_6_the_first_run_that_counts_is_the_answer`, `test_r12_7_a_cold_run_is_always_possible`, `test_r12_8_a_run_without_an_answer_is_no_proof` and `test_r12_9_a_complete_series_holds_in_a_fresh_checkout[control]`.

Ten tests fail on `68883db1`, but show no fault of it. Six need something that the old code did not have: a command to publish (`test_r12_5_publishing_is_cut_off`), an option to check without fetching (`test_r12_5_the_branch_brings_the_packed_files`, twice), an inventory (`test_r12_5_other_bytes_on_the_branch_are_turned_down`, twice), or a record of a check (`test_r12_8_an_open_claim_stays_open`). `test_r12_7_a_new_check_does_not_make_old_runs_current` is about a gap that the repair had opened itself, as in PR 3. And three are about `m3b`, because the reviewed PR 4 wanted a column in its ledger that PR 3 had never written: `test_r12_1_the_published_series_is_the_reviewed_one`, and the case `[m3b]` of `test_r12_8_a_part_does_not_pass_for_the_whole` and of `test_r12_9_a_complete_series_holds_in_a_fresh_checkout`. Ten more pass on both sides. They show no fault either, as in PR 3.

    make review FINDING=R12-M4

**Checked again.** All 64 packed files are on the branch with the digests of the reviewed ledger. The two files that the review pins, `parity/series/m4.json` and `parity/attempts/candidate/m4.json`, are here byte for byte.

## A: A saved run can contradict the difference that it should confirm

**What was wrong.** The evidence for a difference has a row for each engine that ran each function. The row says that the engine agrees, and it holds what the function left behind there. The checker was content with one independent row on each side that fits. It held the others only against engines that ran again, and the processor runs only with `--native`. So the row of the processor could say that it agrees and give another return value, another byte, or no output at all, and the evidence was still accepted. The check without any engine did not notice a wrong row of Unicorn either.

**What holds now.** The file has to agree with itself before anything runs, whichever engines are at hand today. Every row that claims agreement must have left behind all that its side has on record: the return value, every byte of every buffer, and every other byte that counts. One row that says something else is enough to refuse the evidence. The reason names the engine, the function, the place and both values. A run that goes well today does not make up for such a row.

A row also has to be one that a run can leave behind. The tool knows its engines and which of them are independent, so no file can turn the lifted code into a witness for itself. A skipped engine has no result, and one that agrees has no complaint. The row of an engine that ran names the program and the machine code of its own bundle. An engine that was really skipped still takes nothing away from the others.

And an input stays the same input under another name. The tool works out from the file in which state the machine starts, and compares every register that a processor has and every byte that the functions may use. So other words for the same state make no new input, for example another number with the same meaning in the rule for all bytes that no list has. If a conflict is on record for the same start, the difference is not confirmed, and the search does not try such an input twice. A number that is not written down the way the tool writes it is refused, because it could pass for another one.

The list of loads and stores in a row is treated as before. If the same version of the engine runs again, both lists have to be equal. Another version may split a load into two, so a list of another version says nothing for or against the result.

**Evidence.** Commits `76938e7` and `6c89342`. On `15078a08`, 69 of 81 tests fail. On `b56f3b99`, 69 of 81 tests fail as well, the same ones. On `8a2a17ba` all pass. All but three of them start from a genuine witness that Unicorn and the processor confirm on both sides. They change one thing in the file, make the manifest fit, and run the five commands of the review, each as a new process. In 56 of them the old checker accepts the changed copy when it lifts the programs again and runs Unicorn, and in 38 of these it does so with `--native` as well. In the other ten the changed row belongs to Unicorn. The checks with an engine run that one again and compare, so only the check without any engine passed over it. The last three are the search, which tried the same input again under another name and counted it, the reader, which made up the contents of a stack whose rule has the number 0, and the script from the review, `tests/witness/check_saved_evidence.py`, byte for byte as it came.

The controls are `test_a1_the_intact_witness_is_confirmed`, `test_a4_an_engine_that_was_really_skipped_changes_nothing` and `test_a5_another_input_still_decides`. Three more show what the old checker already refused, because it runs the lifted code again each time and compares whole rows: `test_a4_the_lifted_code_does_not_confirm_itself`, `test_a3_what_every_row_lacks_is_missing_all_the_same`, and a conflict that stands next to the word that the engine agrees, `test_a4_a_row_that_no_run_can_leave_behind[left-a conflict next to the word that it agrees]` and `test_a4_a_row_that_no_run_can_leave_behind[right-a conflict next to the word that it agrees]`.

    make review FINDING=A

**Checked again.** The two bundles in `proofs/` are proofs, and both are still accepted in both ways. The published runs with a witness are the ones of the wrong lane, in `m3`, `m3b`, `m3c`, `m3d` and `m3e`. Each of the five holds under the new rule, and a new run in Unicorn and on the processor confirms it.

## A5: Another file about the same input is forgotten when one file is replayed

**What was wrong.** A bundle can have several files about one start of the machine, because an input can have more than one name. `aligncheck replay` gets one of these files. Since the repair of A it also looked at the others, but only halfway. It asked them only if the chosen file was believed already. Take an input that nobody had confirmed yet, and a conflict about it that is on record in another file. If all went well today, the command said `reproduced` all the same (A5a). And it asked the others only for rows that call themselves a conflict. A row that says "agrees" next to another result is refused in the chosen file, and in any other file it went unnoticed (A5b).

**What holds now.** What counts is the input, and not the file. The command gathers every file of the bundle with the same start for both functions, wherever it stands and whatever it is called. Each of them has to pass every check that the chosen file has to pass before anything runs. And all of them have to tell the same story: one output for each function, one first difference, and one record of what an engine did where it agreed. If a file does not, the command ends with status 1. The reason names the file, the engine, the function, the place and both values. An engine that runs today is held against the rows of all these files.

A recorded conflict is another matter. The file that has it is in order, and what it says is that nobody knows what this input does. So the conflict stays on record, and the input stays in doubt under each of its names, with status 2, however well it goes today. The reason names the file and repeats the conflict. It does so even if no engine is at hand. And if nobody can tell which start a file is about, because a number is not written the way the tool writes it, or because an argument and its register do not fit each other, then it could be about this one. So the command stops with status 3.

An engine that was really skipped leaves a gap in its own file, and takes nothing away from the others. A file about another input says nothing about this one. None of these checks needs the processor, and none of them changes the evidence.

**Evidence.** Commit `2497464`. On `3e15b67d` all pass. On `f344b72e`, 66 of 92 tests fail. Every test starts from genuine witnesses of `verify --native`. It puts the history together from copies of them, lists it as the tool would, makes the manifest fit, works out both starts from the files, and runs `aligncheck replay` on the chosen file with and without `--native`, each time as a new process. In 64 of the 66 the reviewed code says `reproduced`. In 26 of these a conflict is on record in another file. That is done for both functions, with another result from Unicorn or from the processor and with two runs that contradict each other, written down by a test or by the tool itself, in the first file or the last one of up to eleven, and with the same start in other words. In 38 the other file is not in order. It has one other bit in a saved return value, one of fifteen rows that no run can leave behind, or another story than the chosen file. Or `result.json` says something about it that it does not say itself, or nobody can tell which start it is about. Of the last two, one is about the reason that the command gives when nothing can run today. The other one is the script from the review, `tests/witness/check_sibling_replay.py`, byte for byte as it came.

The controls are `test_a5a_the_file_with_the_conflict_stays_in_doubt`, `test_a5a_another_input_is_confirmed_next_to_the_conflict`, `test_a5a_a_conflict_still_stands_against_a_claim_on_record`, `test_a5b_a_partial_record_changes_nothing`, `test_a5b_the_changed_file_itself_is_refused` and `test_a5b_a_wrong_row_about_another_input_changes_nothing`. The first five are the controls that the review lists.

    make review FINDING=A5

**Checked again.** The tool never writes two files about one start, because its search does not try an input twice. So only a bundle that somebody has put together can have them. Each published run of the wrong lane has one file with a witness, and no other file about any input. So the new rule changes nothing for them.

## A6: The benchmark believes such a difference, too

**What was wrong.** The judge of the comparisons lets two new processes check the evidence of each run, one without any installed package and one from the programs. Both are commands of the checker, so both had finding A, and neither of them uses the processor again. So a difference counted although the row of the processor in its evidence contradicted it. It settled its comparison, `run --pending` left that out, and the audit passed, as long as the digests around it fit.

**What holds now.** The judge needed no change of its own. The checker refuses the evidence, so the run is on record as one with invalid evidence and gets no confirmation, no credit and no place in the score. The comparison stays open, and the next pending run starts it again.

**Evidence.** The repair is the first one of A, `76938e7`. On `b56f3b99`, 2 of 5 tests fail. On `8a2a17ba` all pass. Each test has a series of its own with one genuine run of the wrong sum, `vdotr-gcc-wrong-sum`. The frozen command of the series has `--native`, so the evidence has a row of Unicorn and one of the processor for each function. One bit of a saved return value changes, and everything around it is made to fit: the manifest, the log, the record of the run, its seal, the ledger, the packed file and the inventory. Then the shared decision, the report, the plan, the next run and the audit look at it, each on its own. With the changed row of the processor the old code counted the run, started nothing, and passed the audit.

The control is `test_a6_the_intact_witness_counts`. The reviewed code already refused a changed row of Unicorn, because the check from the programs runs Unicorn again and holds each entry of the row against the new run (`confirm.retold`). So `test_a6_a_witness_that_contradicts_itself_counts_for_nothing[left-unicorn]` and `test_a6_a_witness_that_contradicts_itself_counts_for_nothing[right-unicorn]` are controls, too. No score counts a run from these tests.

    make review FINDING=A6

## B: A saved answer earns credit, and keeps a comparison from running

**What was wrong.** A check by today's rules writes down in `parity/validated` what it finds about each run. The report, the score and `run --pending` compared the digests in that file with the packed run, and then believed the answer that stood beside them. A digest says which file an answer is about. It does not say that the answer follows from the file. So whoever edited one answer there turned a run that was out of time into a proof. The report counted it, and `run --pending` left the comparison out, started nothing and ended with status 0. A later `check` noticed the fault, but by then nobody had made the run. The reports in the work folder had the same weakness, because whoever edits them can also renew the seal over them.

**What holds now.** No run gets credit, and none is skipped, because of an answer that somebody wrote down. One function decides what counts, `standing` in `parity/candidate.py`, and the report, the score, `--pending` and the Make commands ask it. Each time it judges the packed files once more, in the process that needs the answer.

- `parity/validated` is only something to compare with. If it says something else than the evidence, the command names the run, the field and both values, and the evidence decides. A proof keeps its credit with the claims and numbers that it really has, and a run that was out of time stays without one.
- If such a file has the opposite verdict about a run, two checks contradict each other. Then the comparison stays open.
- A check by today's rules still has to be on record. So old evidence does not start to count by itself after the rules have changed.
- `check` fails if the file is wrong. `check --record` leaves the wrong file as it is, writes a second one next to it, and names the first one there with its digest and what was wrong. It still ends with status 1.
- A process uses a check again only if it made the check itself. It keeps the seals of its own checks in memory, where no file can reach them.

The page about [the comparisons](../parity/README.md#what-a-decision-goes-by) lists what a decision goes by and where each part comes from.

**Evidence.** Commit `6870f75`. On `b56f3b99`, 37 of 70 tests fail. On `8a2a17ba` all pass. Every test runs the real commands in a clone that is thrown away afterwards, on a series of genuine runs: a proof, a difference that two engines have confirmed, a run that a limit of one second cut off, and one whose verdict is a proof although its evidence fails the check. The test edits one record, commits that and nothing else, and then asks one of five who go by it, as the first command in that clone: the shared decision, the report, the plan of `run --pending`, its real start, and the audit. For B1 the Make commands do the same. Then the original record comes back, and all is as before.

| Row of the review | What somebody edits | Before | Now |
| --- | --- | --- | --- |
| B1 | the answer about the run that was cut off: now it is a proof | the report counts it, and `run --pending` starts nothing and ends with status 0 | no credit, and the next run starts |
| B2 | the answer about the proof: one more claim, more obligations, or more that hold | the report repeats a claim and a number of obligations that nobody has shown | the proof counts with what it shows, and the command names the wrong field |
| B3 | the answer about the run whose evidence fails the check: now it is a proof | it counts | no credit |
| B3 | the answers of two runs change places | the run that was cut off counts | no credit for it. If the proof and the difference change places, both comparisons stay open |
| B4 | the answer, both reports, their numbers, and all lists of the record, so that they fit each other | it counts | no credit |
| B4 | the reports in the work folder, with a new seal over them | it counts | no credit |
| B5 | nothing | the proof and the difference count, and nothing runs again | the same |
| B5 | the packed file is gone or changed, or the rules are others than on record | no credit, until the evidence is back | the same |

The controls are `test_b5_evidence_that_fits_settles_a_comparison`, `test_b5_evidence_that_does_not_fit_settles_nothing` and `test_b5_a_cold_run_is_always_possible`.

The other tests that pass on the old code show what it did right. The audit noticed each edit, because `check` judged the packed files afresh and compared the result with the record. A swap of the proof and the difference gave no credit, because then neither has the verdict that its comparison should have. And an invented number changes no plan, because the proof is genuine.

One test is about the record itself. `check --record` used to write over a wrong record, and then nobody could see any more what had been wrong with it. The last test is the script from the review, `tests/witness/check_saved_evidence.py`, byte for byte as it came. No score counts a run from these tests.

    make review FINDING=B

## C: A check passes, and one comparison has nothing to show

**What was wrong.** `candidate.py check` knew every run that somebody had started, and wanted to find each of them on record. But a run of which nothing is left is on record as well, once somebody has said so with `collect --lost`. Then there was nothing to judge, and nothing to complain about. So a series whose only run was lost passed: 0 of 1 attempts judged, 0 of 1 comparisons settled, 0 problems, exit status 0. A proof of another comparison next to it made the gap even harder to see.

**What holds now.** The check settles first which comparisons it is about: the ones on the command line, or else the ones in the frozen record of the series. Each of them needs at least one run whose end the check has just seen for itself in complete evidence. That can be a proof, a difference, or a run without an answer that is fully on record, such as one that was out of time. A launch, a row in the ledger, a lost run and the record of an earlier check show nothing of the kind.

- If a comparison has no such run, the check names the series, the comparison and each of its runs with the reason, and ends with status 1. The record of the check says the same under `without an outcome`. A second series that is complete does not help: `check --every` fails, and names the one that is not.
- A check that nobody asked for any comparison fails as well.
- Complete is not the same as proved. After a lost run, a good one is enough for the comparison, and both names stay on record. A run that was out of time is an outcome, but no proof.
- A published file cannot be given up. `collect --lost` refuses a run whose packed file is here or was published. If such a file is missing or damaged, the check fails and names it, even if another run of the same comparison is in order.

**Evidence.** Commit `2ffb47c`. On `b56f3b99`, 5 of 13 tests fail. On `8a2a17ba` all pass. Every test runs the real commands in a clone that is thrown away afterwards, on a series of genuine runs. For a lost run the runner is killed right after the launch is on record, and then `collect --lost` says what happened.

| Row of the review | What the series has | Before | Now |
| --- | --- | --- | --- |
| C1 | one run, cut off, and the loss is on record | "0 problems", also with `--record` and with `make parity-recheck` | status 1, with the comparison, the run and the reason |
| C1 | the same next to a complete series, with `check --every` | every series is "as published" | status 1, with the name of the series that is not |
| C2 | one comparison with one or two proofs, and one with only a lost run | "0 problems" | status 1 for both together, and 0 for the first one alone |
| C3 | a good run after a lost one | status 0, and not a word about the lost one | status 0, and the check names both |
| C4 | one run that was out of time | status 0, and no proof | the same |
| C5 | a published file is gone or damaged, and another run of the comparison is in order | status 1, with the name of the file | the same |
| C6 | a complete series, one that asks for nothing, and one that is asked for three more comparisons | status 0, 1 and 1 | the same |

The test for C3 shows a smaller gap than the others. The status, the credit and the ledger were right before, and only the check kept quiet about the lost run.

The controls are `test_c6_a_complete_series_passes` and `test_c4_a_run_that_was_out_of_time_is_an_outcome`. Three more show what the reviewed check already refused. It looks for each packed file on record, compares its digest, and holds the ledger against the published inventory, so `test_c5_a_published_file_cannot_be_given_up` passes on both sides. It counts what was asked for before it looks at any run, so `test_c6_a_series_that_asks_for_nothing_is_not_complete` does as well. And it looks for a run of each comparison, so it names the ones that have none in `test_c6_a_larger_request_names_what_is_missing`.

    make review FINDING=C

## A-M4: A saved run can contradict a difference with AVX, or a finding about a signal

**What was wrong.** What A says about a return value went for a signal as well. PR 4 knows functions that a signal stops. If only one of the two functions is stopped, the finding goes into `fault.json`, with the signal and the place in the code for each engine. A row there could name another signal or another place, or say that the function came back, and still say that it agrees. The engine also writes in its own words what stopped the function, and nobody read them. Two registers could be missing, too: `fs` and `gs`, for which every run of this version has a value.

One part was right. Unicorn cannot run AVX, so such a witness has only the row of the processor for each function. If this row has another output, nobody confirms the difference any more, and the old code refused it.

**What holds now.** The merge brought the rule of A here, and the rule needed one thing more. An engine that agrees had to have nothing to say. But about a function that a signal stops it always says something, so the rule turned down a genuine finding. Now these words have to be the ones that this engine writes about the signal and the place in its output. No word at all is refused as well.

A file of an earlier version names neither `fs` nor `gs`. It still says in which state the machine starts. So if there is a conflict about the same input in a second file, and that file names both, the conflict counts. A register that one of two files leaves out does not make another input.

**Evidence.** The merge `b1b69a7`. On `3e15b67d` all pass. On `d5bedb82`, 16 of 20 tests fail. That was the last PR 4 before the repair. In fourteen of them a row about the signal is wrong, in Unicorn's record or in the processor's. The old checker accepts six of these copies with each of the five commands of the review: the output is right there, and the engine's own words are about another signal or another place, or there are none. It accepts four unless the processor runs again, and four only in the check without any engine. The last two are about the registers: a file of today without `fs` and `gs`, and the published wrong lane of the series `m3c`, with a conflict about the same input beside it.

The controls are `test_a1_the_intact_witness_holds` and `test_a2_with_avx_one_bit_of_the_only_witness`.

    make review FINDING=A-M4

## A5-M4: Another file about the same input is forgotten, also with AVX and with signals

**What was wrong.** The merge of the first repair had both gaps of A5 as well, and they reached further here. If a signal stops only one of the two functions, the finding stands in `fault.json`, and any other input on which that happens has a file like every input in doubt. `aligncheck replay` never looked into `fault.json` when it ran another file. With AVX, nothing runs without the processor. So by default a wrong file next door did not even delay the answer: the command only said that nobody had confirmed the input. And a file could have a difference between two results and a finding about a signal at the same time. The command took one of them and passed over the other.

**What holds now.** `fault.json` is a file about an input like all the others, and the rule of A5 is about all of them. A conflict in it counts for every file with the same start, and a conflict in any of them counts for it. A row about a signal has to name the signal and the place that its side has on record, also in a file that nobody has asked about. If one file says that both functions return, and another that a signal stops one of them, the two contradict each other. A file that says both contradicts itself.

The files of earlier versions know neither `fs` nor `gs`. They are about the same start as a newer file that names both, whichever of the two is replayed.

**Evidence.** The merge `57e1a64`. On `3e15b67d` all pass. On `012ca545`, 25 of 35 tests fail. In 23 of them the command says `reproduced` there, and in two, both with AVX, it says `not confirmed` where it has to reject the claim. The ten that pass are the controls: `test_a5a_a_conflict_about_a_signal_stands_against_a_claim`, `test_a5a_another_input_is_confirmed_next_to_the_conflict` and `test_a5b_a_partial_record_changes_nothing`.

**The script of the review here.** It builds its witness with two things from the inside of PR 2 that are different now. An output there has one return value, and here it can have several results, each with its name. And the function that writes a witness has another name. So `tests/witness/on_this_version.py` hands both to the script, and the script stays byte for byte as it came:

    python3 -BS tests/witness/on_this_version.py tests/witness/check_sibling_replay.py

That hides nothing. On `f344b72e` the script prints the same words with this help as without it, and on `012ca545` it finds all four decisions wrong. Here it finds none.

    make review FINDING=A5-M4

## B-M4: A saved answer closes an open claim of a proof

**What was wrong.** Some proofs of PR 4 leave a claim open, and say so. `s122-llvm` is one of them. Both functions give the same result, and both return. But for six questions about its accesses the solver found a state in which one leaves the named memory, so nobody says that the accesses are safe. The record of the last check said the same. If somebody edited the record, so that this claim was proved as well and nothing was open, the shared decision repeated it, and so did the report. The run counted before and after. But the page with the results would have shown a claim that the evidence does not bear out.

**What holds now.** The merge brought the repair of B here. What a run shows comes from its packed file, also what it leaves open. The record is held against that, and every command names the field that differs.

The packed files of the large series are on a branch of their own. So a check can have the files of one comparison and not those of another. It names the one that it could not look at, and fails. If somebody asks for a single comparison, only the files of that one have to be there.

`parity/transfer.json`, which has the solver's answers about the case files, belongs to the rules here. If it or another file of the rules is missing, their digest says so, and then no record of an earlier check fits. The script of the third review makes a small checkout, without that file and without `transfer.py`, which asks the solver. The judge does without both as long as there is no proof, and no proof counts there. The script finds none of the three faults.

**Evidence.** The merge `b1b69a7`. On `3e15b67d` all pass. On `d5bedb82`, 2 of 5 tests fail. `test_b2_no_record_closes_an_open_claim` edits the record of `s122-llvm`, and there both the decision and the report repeat the edit. `test_c5_a_check_names_the_comparison_whose_file_the_branch_lacks` takes the file of one comparison away from the branch. The old check named it and failed, as it should. But it also failed when somebody asked for the other comparison alone, because it wanted the files of the whole series.

The other three pass on both sides and are controls. In `test_b5_a_record_is_no_substitute_for_evidence_that_nobody_can_get`, the old decision looked for the packed file first, and gave no credit without it, whatever the record said. In `test_c1_a_check_without_any_evidence_names_all_64_comparisons`, the old check named every run whose file it could not get. And `test_the_ledger_is_the_one_that_the_review_names` makes sure that all of them work with the published files.

    make review FINDING=B-M4

## B-CLAIM: A saved answer about a case file gives credit

**What was wrong.** A proof can be right and still show less than the authors claim. Its case file may leave out some inputs, or a result. So `transfer.py` asks the solver, for each of the 59 case files, whether the authors' claim follows from a proof for it. The answers stand in `parity/transfer.json`, and a run counts only with a yes there. But that yes was also enough. Nobody asked the solver again, except `make parity-prepare` and `make parity-recheck`.

Take a case file that leaves out a count of 15. The proof for it is right, and the saved answer says that it shows too little. If somebody turned this answer into a yes, and then had the runs checked by the rules with the new answer, the proof got the credit of the theorem. The shared decision chose it, the report counted it, the audit called the series settled, and `--pending` no longer named the comparison.

**What holds now.** Whoever judges a proof also asks the solver whether the authors' claim follows from it. The question is about the two functions and the contract in the evidence, and the answer lives in the process that asked, like the results of the two checks. For the 59 proofs of the series `m4c` this takes 18 seconds in all, and every one of them shows the whole claim. The record of a check in `validated/` has a line that says so.

`transfer.json` can still keep a run from counting. Its yes gives no credit. If it says yes and the solver says no, every command names the run, and says what its proof leaves out.

A test also lists every file that a decision opens. Two of them hold saved answers: `transfer.json`, and the record of the checks. Both have tests here which show that a yes in them gives no credit. If a decision ever opens a file that is not on the list, the test fails.

**Evidence.** Commit `031d813`. On `3e15b67d` all pass. On `1f89bfed`, 11 of 17 tests fail. In ten of them somebody edits the saved answer about the smaller case file, in one of two ways, and one of the five consumers gives the credit. The last one looks for the solver's answer in the record of a check, and finds none. The controls are `test_b_the_solver_says_yes_again_for_the_real_case_file`, where the same edit is about the real case file and the run counts as before, and `test_b_a_decision_reads_no_other_saved_answer`.

    make review FINDING=B-CLAIM

## IDENTITY: Two archives of one launch, and each table counts another one

**What was wrong.** Each launch of the authors' checker is sealed in an archive under `parity/attempts`. The request inside says which launch it is, but nobody compared that with the name of the file or with the other archives. So somebody could put a second archive of a published launch beside the first, with another answer and a seal that fits. The check against the published list kept the last archive of a launch. The summary and the report counted the first one. If the copy came first, every command was content, and nobody agreed: the published list said `equivalent`, and the report said `not_proved`, about one launch.

**What holds now.** `ledger()` in `checker.py` opens every archive and reads which launch it is of. If two are of one launch, it stops, even if both are the same and even if neither has the right name. Then every file has to be called exactly after its launch. Only after that does anything judge, compare, count or plan, and it works with the bytes that were checked. The commands `collect`, `check`, `publish` and `run` start there, and so does the report. A second launch of the same comparison has a name of its own. It stays beside the first one, and the first one still gives the result.

The fault had neighbours, and they are closed as well:

- An archive can fail to name its launch, or name two. Such an archive stops everything.
- A file that ends with `.TAR.XZ` was passed over without a word. Now it is an archive with a wrong name.
- `collect` wrote the archives of new launches first and looked at them afterwards. Now it looks first.
- `checker.py run` with the name of a case did not look at the archives at all.
- If the old ledger had two rows for one launch, `collect` compared only the last one with the archives.
- `published.json`, `ledger.json` and `frozen.json` could say something twice, and the last word won.

The runs of our own tool do not have this gap. A packed file is found by the name of its attempt and by its digest, and what it holds has to be of that attempt. A second row, a second start or a second entry is refused, and `tests/test_parity_history.py` has tests for that.

**Evidence.** Commit `d4259b9`. On `7c97046b`, 128 of 131 tests fail. The review came with 97 of them, and they are in the file as they came. `test_archive_identity` reads eight bad sets of archives in six ways, each with the ledger as it was and with one that fits the bad set. On the old code, 41 of these 96 work through the bad set to the end, 28 start a launch or judge the runs of our own tool, 8 write into the folder with the evidence, and 19 stop for another reason, for example because the ledger does not fit the archives. Of the others, `test_sets_of_archives_at_random` holds 250 random sets against a second opinion about which of them are sound.

Three tests pass on both sides and are controls. In `test_archive_identity_valid_retry`, a second launch with a name of its own is collected and published, and the first one still counts. `test_every_launch_of_this_repository_says_its_own_name` reads the 76 archives without `checker.py`. And in `test_a_ledger_with_two_rows_of_one_launch_is_not_written_over[last]`, the wrong row happens to be the one that the old `collect` looked at.

    make review FINDING=IDENTITY

## PRESERVE: Collecting can write over an archive that is there already

**What was wrong.** `checker.py collect` gives each launch that has ended an archive of its own. It read which names were in the folder, and then wrote an archive for each launch whose name was missing. But such a list is out of date as soon as it is made, and it has names, not files. On a Mac, a name that ends with `-trial.tar.xz` and one that ends with `-TRIAL.tar.xz` belong to one file. So the record of a second launch took the place of a published one, and the message about a wrong name came after that. And if somebody else put an archive there after the list was made, `collect` replaced it, and said that all was well.

**What holds now.** The file system decides, because only the file system knows. `collect` makes each new archive with `open("xb")`. That creates a file or fails, whether a file, a link or a folder is at the place. If it fails, `collect` stops and names the launch that it could not pack. The other archive, the ledger, the published list and the frozen digests stay as they are. `collect` never opens an archive for writing a second time, and never removes one.

The fault had two neighbours, and they are closed as well:

- After such a stop, the next `collect` found an archive with the right name. It took this one, and did not look at the folder of this machine that says something else. Now both have to give the same row of the ledger. If they do not, `collect` stops each time, until somebody has found out which of the two is right.
- The comparison with the old ledger came after the new archives were written. Now it comes before, and so does the one with the folders.

If the disk is full, a part of an archive can stay behind, as before. It counts for nothing, because every command reads all archives first and stops at this one. The message says that the file has to go. `collect` does not remove it, because nobody can tell for sure whose file that would be.

**Evidence.** Commit `9c626dd`. On `e0bf1912`, 14 of 18 tests fail. `test_collect_preserves_archive_created_after_scan` came with the review, and it is in the file as it came. In `test_a_place_that_is_taken_stays_as_it_is`, six different things turn up at the place after `collect` has looked. One of them is a second name for the file of a published launch. That is what a Mac makes of two names that differ only in capitals, so this row shows the fault of the Mac on every system. In `test_somebody_takes_the_place_at_the_very_last_moment`, the other archive appears right before the call that makes the new file, whichever call that is. A repair that only looks once more before it writes passes the test of the review, and fails this one.

The four rows of `test_a_folder_that_agrees_with_its_pack_changes_nothing` pass on both sides and are controls. They collect a launch again that has its archive already. The folder is as it was, or has one file more or less, or has its request written in another way.

Three more tests are in the file and not on this list. How `test_collect_preserves_published_archive_on_case_collision` from the review ends on the old code depends on the file system: it fails where capitals do not count, and passes where they do. In `test_several_collect_at_once_and_one_gets_the_place`, four processes start at the same moment. Now exactly one of them gets the place, and on the old code chance decides what they leave behind. And `test_a_write_that_is_cut_off_is_no_pack` looks at what the full disk leaves.

    make review FINDING=PRESERVE

## PRESERVE-OWN: Collecting our own runs has the same fault

**What was wrong.** PRESERVE is about the launches of the authors' checker. `parity/candidate.py collect` packs the runs of our own tool, and it wrote over archives as well. It made a complete scratch copy of each archive and then renamed it, and a renaming replaces whatever has the name by then. This did not even take a race. An archive that the ledger did not name yet could be at its place for days, with another answer about the same run. `collect` replaced it, wrote a ledger that fits the new one, and returned success.

The ledger itself could lose a run in a similar way. If two processes collected the same series at once, both read the old ledger, and whoever wrote last took out the rows that the other one had added. The next `check` noticed it, because every run is on record as started. But R12 says that a ledger must not lose a run at all.

**What holds now.** The last step is a link and not a renaming. The file system refuses a second file with the same name, however late somebody else came there, and a reader still finds a whole archive or none. `collect` also looks at all places before it writes anything. If something else is at one of them, it stops with status 3 and names the run, and no file has changed.

There is one harmless case. If an earlier `collect` was stopped after it had packed the runs and before it wrote the ledger, its archives are at their places. They hold the very runs that are on this machine, byte for byte. Then they stay as they are, and the ledger names them. The old code packed the runs once more. Each archive also holds a check of its run, with the time of that check, so the new files had other bytes.

And only one process at a time collects a series. Another one waits for it, and then reads the ledger that it has left.

**Evidence.** Commits `54bcf99` and `8d001a2`. On `aa64ed73`, 14 of 15 tests fail. They are in `tests/test_r12_places.py`, and they type the real commands in a throwaway clone, where two runs wait for `collect`. In the eight rows of `test_a_place_that_is_taken_stays_as_it_is`, something else is at the place of the second run: another answer about it, the run with one more file, a published archive, a part of the right archive, an empty file, a link to an archive, a link to nothing, or a folder. In `test_somebody_takes_the_place_at_the_last_moment`, the other archive appears right before the call that puts ours there, whichever call that is. In `test_a_run_that_is_collected_meanwhile_stays_on_record`, one `collect` stands still right before it writes the ledger, and another one adds a run.

`test_the_clone_has_two_runs_that_wait` passes on both sides and is the control: both runs are packed, and a second `collect` changes nothing. One more test is in the file and not on this list. In `test_two_collect_at_once_and_agree`, two processes start at the same moment, and on the old code chance decides whether the ledger fits the archives.

    make review FINDING=PRESERVE-OWN

## OWN-CODE: A program that writes over its own code is proved equal

**What was wrong.** A proof takes the code of a function, and the constants that it reads, for what the file says. A strict contract keeps all stores away from there, and that is a part of the proof. A historical contract says nothing about it. So the lifter has to refuse such a store, and it did, if it knew the address. But it follows an address only within a block. If a jump came between the instruction that sets the address and the one that stores there, or if the address took a detour through the stack, nobody noticed. A function that turns its own `return 1` into `return 2` before it gets there was proved equal to a function that returns 1.

The full check had a hole of its own. An earlier version of the lifter began more blocks, and its evidence still counts. So the check began its blocks where the evidence has them. A border right before the store hid it, even where the lifter by itself would have refused the function. So forged evidence passed the check, and genuine evidence about some of these functions did not.

**What holds now.** The lifter's own reading of the file decides what is refused, wherever the evidence begins its blocks. And if a test run stores into the code or the constants of its function, that is unsupported behaviour, and the verdict is `UNKNOWN`. A check of a saved proof runs the tests again, until every store has had its turn. So it also rejects a proof from a version that did not look.

The tests alone were not enough. A function that writes over itself for one number out of 2^32 was still proved equal, because no test had that number. So now the solver also has to rule out every such store, in each proof under a historical contract and in each check of one. `test_nobody_proves_a_function_that_rarely_writes_over_its_own_code` has such a function.

One assumption is left, and [contracts.md](contracts.md) names it: no caller hands over the code itself as a buffer or as a common stack.

**Evidence.** Commit `aa2adef`. On `f11a3531` all pass. On `aa64ed73`, 76 of 111 tests fail. The programs are in `fixtures/src/itself.c`. They have five ways to such a store, on x86-64 and on AArch64, once with a function that writes the same 1 again and once with one that makes it a 2. In `test_there_is_no_proof`, the old code proves the 16 functions that get to the store in one of the last four ways, all under the historical contract. The other 24 rows have a strict contract, or the address right before the store, and pass on both sides. `test_a_border_in_the_evidence_hides_nothing` is about forged evidence, and the old check accepts it in all eight rows.

`test_what_they_do_where_a_program_may_change_its_code` passes on both sides and is the control. In an emulator that lets a program change its code, the functions with a 2 really return 2.

    make review FINDING=OWN-CODE

## MADE-UP: A value that the lifted code makes up counts as confirmed

**What was wrong.** The manual of x86-64 leaves a few values to the processor. It says how far the estimates of `rcpps` and `rsqrtps` may be off, but not what they are. If `bsfl` or `bsrl` finds no bit, some older processors clear the upper half of the register, and all others leave it alone. Older editions of the manual left all of that register open, and also what a shift by more than 16 gives for two registers of 16 bits. A proof takes such a value for anything at all, and that is right. But when the lifted code runs, it has to put something there. Unicorn has to do so as well, and it takes the same value. The tool took that for a confirmation by an independent engine.

So it called functions `DIFFERENT` that give the same on the usual processors of today. One of them asks whether the estimate of 1/3 has all 24 bits of that number, which is never the case. Another one looks for the first bit of zero, and Unicorn does then what only the older processors did. With `--native`, the processor contradicted the other two. That kept the wrong verdict away, but it also blocked right ones.

**What holds now.** Each run keeps track of what comes of a value that the lifted code has made up: registers, bytes in memory, and the way through the function. If something that the contract compares comes of one, no engine is asked, and the input stays open. Such inputs are tried last, and others can still show the difference. If the value gets lost on the way, everything counts as before.

This has a price. Two functions can differ in an estimate so that only ordinary numbers show it, as with 1/x and 1/2x. No engine can confirm that, so the verdict is `UNKNOWN`.

**Evidence.** Commit `d1464af`. On `aa64ed73`, 24 of 42 tests fail. The programs are in `fixtures/src/guesses.c`. In `test_functions_that_are_equal_there_are_not_called_different` there are seven pairs that give the same on this processor. The old code calls all seven `DIFFERENT`. With the processor as a third engine it finds a contradiction. The other tests that fail are about a division by zero that no processor makes, about a difference that only ordinary numbers show, and about one that a zero shows, too.

Three tests pass on both sides and are controls. `test_the_emulator_makes_up_the_same_value` runs both functions of each pair in all three engines. The lifted code and Unicorn agree about the first one, and the processor gives something else, namely what the second one gives. In `test_a_value_that_gets_lost_does_no_harm`, another number takes the place of the made-up one, and the difference is confirmed. `test_equal_functions_are_still_proved` has three proofs about functions with such values.

    make review FINDING=MADE-UP

## STRAY: Both decoders overlook a byte that the processor does not take

**What was wrong.** The lifter takes an instruction only if two decoders agree about it, Capstone and VEX. But both can overlook the same thing. On x86-64, no byte `0x66`, `0xf2` or `0xf3` may stand before an instruction with a VEX prefix, and the processor stops there with an error. Both decoders can read past such a byte, and they do so before 267 of the 275 names of this kind that the lifter accepts. The lifter asked Capstone whether there is a prefix, and Capstone did not say. So a function that stops at its first instruction was proved equal to one that computes something. The same goes for a lock prefix, `0xf0`, before a `movq` from one register to another. The byte `0x66` before a jump is another case: Intel's processors ignore it, and AMD's then jump to an address of 16 bits.

On AArch64, a load can put the number that it loads where the address is, and move the address on as well. Arm's manual leaves open what is in the register afterwards. VEX refuses 20 of these 26 loads and stores of one register, and all of two registers. But it reads the other six, `ldrsw`, `ldrsh` and `ldrsb`, as if the address always won.

No compiler and no assembler writes any of this. It showed when we took every sample of the lifter's tests, turned each of its bits and added each prefix, and let a processor run what the lifter still accepted.

**What holds now.** The form of an instruction names the prefixes of its opcode, and the lifter accepts only the forms in a tested sample. So a prefix counts only where an assembler has put it. And the lifter itself refuses every load and store that moves on what it loads or stores.

**Evidence.** Commit `de22a44`. On `aa64ed73`, 25 of 33 tests fail. The programs are in `fixtures/src/stray.c`. In `test_there_is_no_proof`, the old code proves all ten functions equal to a twin without the fault. `test_the_full_check_turns_an_older_proof_down` checks such a proof, and the old check accepts it. The other two tests that fail go through every form with each prefix, and through every load and store with a moving address.

Three tests pass on both sides and are controls. In `test_the_processor_stops_at_the_prefix`, the processor stops with SIGILL at three of the functions, and their twins return. `test_the_twin_is_still_equal_to_itself` and `test_the_same_with_another_base_is_accepted` show that the repair refuses nothing else.

    make review FINDING=STRAY
