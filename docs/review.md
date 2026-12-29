# The review of PRs 1 to 4

The review found nine faults, R1 to R9. This page says for each one what was wrong, what holds now, and which evidence there is. A finding has its section here once its repair is in this branch.

`make review` repeats the evidence. For each finding it unpacks the commit that had the fault, puts today's tests into it, and runs them there and here. [review.toml](review.toml) names the commits, the tests and the files that the old commit needs to run them. [review.json](review.json) keeps how each test ended on the old code, with its complaint. A *control* is a genuine case that has to pass on both sides. It shows that the others fail because of the finding, and not because they cannot run there.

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
