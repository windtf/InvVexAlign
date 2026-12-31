# The comparisons of the PLDI 2019 paper

The paper [*Semantic Program Alignment for Equivalence Checking*](https://theory.stanford.edu/~aiken/publications/papers/pldi19.pdf) reports 59 comparisons: 28 loops from the TSVC suite, each compiled by GCC 4.9.2 with `-O1` and compared with two optimized versions, plus three examples. This folder holds all 59, as machine code, with everything needed to make them again. The [results](../docs/parity.md) are on their own page.

| Here | What it is | Made by |
| --- | --- | --- |
| `benchmarks.json`, `paper.json` | the list of comparisons, and the outcomes in the paper's Figure 10 | hand |
| `contracts.toml` | what each comparison claims, and how the authors searched for the proof | hand, read by `contracts.py` |
| `acceptance.toml` | every condition for finishing this work, with the tests that show it | hand, read by `acceptance.py` |
| `toolchain.json` | the compilers, pinned by hash | hand |
| `sources/` | the authors' C files, linker scripts, options and read-only data, unchanged | `importer.py` |
| `archive/` | the assembly text of both functions in each of the authors' 57 archived runs, and how the run ended | `importer.py` |
| `tests/` | the test inputs that came with the three examples | `importer.py` |
| `binaries/` | seven binaries, and their disassembly for people to read | `rebuild.py`, `manifest.py` |
| `binaries/mutants/` | some of them again, each with one deliberate mistake that `mutants.toml` describes | `rebuild.py` |
| `provenance/` | the same programs built in two other ways, to explain where they differ from the authors' | `rebuild.py` |
| `manifest.json` | one record per comparison: both functions, their code, where it comes from, and how it agrees with the authors' evidence | `manifest.py` |
| `checker/` | scripts that build and run the authors' checker, and the exact files that it reads | `checker.py` |
| `attempts/` | every launch of the authors' checker, sealed, the ledger that follows from them, and the inventory of what was published | `checker.py`, `success.py` |
| `cases/`, `states/` | the same 59 comparisons as case files of this project's tool, with five variants, and entry states taken from the authors' tests | `cases.py`, `states.py` |
| `strict/` | the paper's two string length functions with a limit on what they may read, and four cases next to it that have to fail | `strict.py` |
| `wider/` | loops with vectors on x86-64 and AArch64, which the authors' checker cannot compare, in two builds, right and wrong | `wider.py` |
| `further.toml` | the verdict that each case in `strict/` and `wider/` needs, and the condition of the contract that it stands for | hand |
| `plan.toml`, `series/` | how this project's tool runs on them, and what each run of a series has to be | hand, frozen by `series.py` |
| `attempts/candidate/` | the runs of this project's tool that the results rest on, and for each series a ledger and a log of what was started | `candidate.py`, `judge.py`, `history.py` |
| `published/` | the inventory of each published series: every run that there has to be, and where its files are | `candidate.py`, `history.py` |
| `validated/` | what a check by today's rules found out about the runs of a series, also of an older one. It is only there to compare with | `candidate.py` |
| `baseline/before.json` | what this project's tool said about the 59 before this work | `baseline.py` |
| `baseline/suite.json`, `baseline/suite.md` | the outcomes of the project's own 40 cases at that time, and the report on them | `suite.py` |
| `frozen.json`, `reviewed/` | hashes of the state that was reviewed, and a copy of it | `frozen.py` |

Each script says at its top how to run it.

`make parity-prepare` repeats the import and the builds, compares both with the committed files, and runs the checks below. It needs Docker, and it fetches the authors' repository. `make parity-baseline` measures what is still pending. That takes days, because each of the 59 comparisons gets up to an hour, and it can be interrupted.

## Are these the programs from the paper?

The authors published their sources and the logs of their runs, but no binaries. The logs contain both functions as assembly text. `listing.py` compares our machine code with that text. It decodes the bytes that the symbol table assigns to each function, turns both sides into typed operands, and reports the first difference with its address, its bytes and both readings. The authors' notation has a few spellings of its own. Each is explained at the top of `listing.py`, and the manifest counts its uses.

All 112 functions agree, and every byte of each is accounted for.

The code lies at other addresses than in the logs, and we know why. The authors later added a kernel, `s115`, and a matrix for it. Without these two, the same compilers put all 112 functions exactly where the logs have them. `provenance/archived-layout` holds these builds.

It took the right compiler. "GCC 4.9.2" is not enough to say which one it was:

| Compiler for `-O1` and `-O3` | Functions that agree with the archive |
| --- | ---: |
| Debian 8's GCC 4.9.2 | 112 of 112 |
| the official `gcc:4.9.2` image | 110 of 112 |
| GCC 4.9.4, which the authors' Docker image has today | 80 of 112 |

Clang's side was built by Clang 3.4 from the authors' image in every case.

The evidence for the three examples is weaker:

- `strlen` has a log of its own in the artifact, next to its source. Both functions agree with it.
- `aplas17` has no log. We know its source, its flags and its compiler, and the authors' own makefile gives the same code in their image.
- `paper_example` has no log either, and here the compiler matters. GCC 4.9.4 computes the end of the array in `bitflip` with two other instructions than GCC 4.9.2. The manifest records both versions.

The authors' checker does not read binaries. It reads assembly that `stoke extract` makes of them. `checker/inputs` holds these files, and the same comparison shows that all 118 are the code in our binaries.

## Runs of the authors' checker

`checker.py` launches the public version of their tool in their own Docker image, built again from a clean checkout. Each launch records its inputs before and after the run, the limits in force, the one core it may use, the hashes of every program involved, and both output streams. A run counts only if all of this fits together. A log that is cut, stale or contradictory gives no answer, whatever it says.

Records can fit together and still answer another question. So a run is also held against what is known outside it. The comparison in `contracts.toml` decides the command, the settings of the search and the files, and the series decides the limits. What GNU time was given, and which program the process table shows under the number of the process, have to say the same.

*Equivalent: yes* is one line at the end of a log, and one line is easily copied. `success.py` reads the rest: the alignment that the log ends with, and the solver's answer to each question about it. Every edge must lead through the two programs. Every step must have its answer, given after the last change to what was known at its start. And the entry and the exit must say what the theorem says. Their tool goes on without an answer in two cases, after an error of its solver, and when one fact takes the place of another that failed. Such steps are counted and shown in the report.

A pile of sealed runs cannot say which ones are missing. So `attempts/published.json` names each launch that was published, with its outcome and the digest of its record, and `frozen.json` has the digest of that file. A launch that is gone or changed stops every command of `checker.py`, and the report as well. One that turns up later with an earlier time never comes before a published one. `checker.py publish` adds new launches at the end, and it changes nothing else.

Every archive also says which launch it is of, in the request that it holds. `checker.py` goes by that name, and not by the name of the file. If two archives are of one launch, nobody can tell which of them is right, even if the list agrees with one. Then `checker.py` collects, checks, publishes and launches nothing, and there is no report. The message has the name of the launch and of each file. The same happens if a file is not called exactly after its launch, or if its archive does not say which launch it is of. All this comes before anything is counted, compared, launched or written. A second launch of the same comparison has a name of its own. So it stays beside the first one, and the first one still counts.

Nothing ever writes over an archive. `checker.py collect` makes each new one in a way that the file system refuses if anything is at its place. So it does not matter who took the place, or when, or whether capitals count on this machine. Then `collect` stops, names the launch, and leaves everything that is there as it is. If a launch has its archive already, its folder on this machine has to say the same. If it says something else, `collect` stops as well, each time, until somebody has found out which of the two is right.

A crash is reported with its signal. If the process was close to its memory limit, the report says so, but the limit is then only a guess.

The series `main` has one core, one hour and 12,000,000 KiB of address space. Other limits go into other series, which never count for the main one.

All 59 comparisons have run in it, and `docs/parity.md` says how each run ended. A run without an answer says nothing about what their tool can prove. The authors let a pool of cloud machines check the steps of a proof, with two solvers and two ways to model memory (section 5.1 of the paper). Here one core has an hour for everything. What the paper reports is in the column *Paper*.

## Runs of this project's tool

`make parity-case CASE=s000-gcc` runs one comparison, and `make parity-paper` runs all that are still open. A run is what a user would do: `aligncheck verify` with the case file, in a new process. Nothing tells it which answer is expected.

Anybody can write a folder that looks like a run. So a run shows nothing by itself:

1. **It is held against a record that was there before.** `python parity/series.py freeze NAME` writes down, for a series of runs, all 59 comparisons and their variants with the digests of contract, case file and both programs, and in the same way the cases in `further.toml`. It also fixes the source of the tool, the versions of the packages that read machine code, the solver, the limits, and the command word by word. A run has to agree with this record in every part, and nothing may be missing or added. Whether the search was automatic follows from the case file. It is not a remark that somebody makes.
2. **Its evidence is checked again.** `judge.py` starts two new processes. One has no installed package and works out the whole proof from the saved semantics. The other lifts both programs again and runs the input of a difference on both of them. Both hold the evidence against the case file of this checkout, which has the hashes of the programs. The solver answers every question again.
3. **Only then does it count,** and only if its answer is the expected one, and if the authors' claim follows from it. A proof can be right and still leave out some inputs or a result that the authors speak of. So `judge.py` asks the solver, for the functions and the contract in the evidence, whether anything is lost, and it asks again each time that it judges a run. `transfer.py` has the questions. Two runs with contradictory answers settle nothing. A run that fails any of this stays where it is as `invalid_evidence`, with the reason, and the comparison stays open. If a check cannot run, or something cuts it off, the run is `unchecked`.

The cases in `further.toml` are not among the authors' 59, so no claim of theirs has to follow from an answer there. The list says which verdict each case needs. The case file does not say it, and neither does anything else that the verifier gets. Four of the five string length cases have to fail. In two of these a function can read outside its memory, so there are no two results that could differ, and the answer has to be UNKNOWN. Such a run counts only if it gives the reason that the list has for it. That is not enough, because anybody can write a file that says UNKNOWN. A proof or a difference can be checked from its evidence, but nothing in a folder can show that the tool found no answer. So the judge runs the same command once more, and the tool has to say it again today. `python parity/candidate.py run --further` runs these cases, and the results have a table for them.

A proof can be complete for the comparison and still leave something else open. The paper's claim about `strlen` does not say where the string is, and one of the two versions reads whole words, also beyond the end of the string. So the proof shows that both give the same length, and nothing about memory safety. The page with the results has one column for memory safety and one for return, and a gap there does not count against the comparison.

Which runs count is one decision, and `standing` in `candidate.py` makes it. The report, the score and `make parity-paper`, which leaves out what is settled, all ask there. So nothing can be counted by one of them and run again by another. A run counts only as long as its packed file is here and has its digest, and only for the frozen record and the rules that it was judged by. If one of them changes, it no longer counts until somebody judges it again. The rules are the source of the tool, the scripts that judge, keep and count the runs, and what they know about the authors' claims.

### What a decision goes by

Each time somebody asks which runs count, both checks of every run are made again, by the process that needs the answer. It starts from the packed file, and takes about two seconds for a small run. So the answer rests on these five things and nothing else:

| What | Where it is | How a change would show |
| --- | --- | --- |
| what the run had to be | `series/SERIES.json`, from before the first run | `frozen.json` has its digest, and so has the record of every run |
| the run with its evidence | the packed file | the ledger has its digest, and once it is published, the inventory has it as well. `frozen.json` has the digest of the inventory |
| what the authors claim | `contracts.toml` | the frozen record has the digest of each contract. `python parity/contracts.py --check` runs the authors' own scripts and compares what they ask |
| the rules | the source of the tool and six scripts in this checkout: `judge.py`, `series.py`, `history.py`, `candidate.py`, `transfer.py` and `contracts.py` | they are the program that runs. An old check says by which rules it was made |
| the solver | the program on this machine | the frozen record has its digest |

Everything else only repeats an answer: `validated/`, `transfer.json`, `report.json`, `docs/parity.md`, and the reports of checks in the work folder. Anybody can edit these files, and make every digest next to them fit. None of them can make a run count, because the answer that counts is not read there. The ledger repeats some facts about each run as well, such as its time. The page shows them as the packed file has them. The process keeps its own answers in memory, where no file can reach them, and forgets them when it ends.

The files in `validated/` do two things. They show that somebody has checked a run by the present rules, and without that it does not count. So the runs of an old version do not start to count by themselves when the rules change. And they are held against what comes out now. If one of them claims another verdict, another claim or another number, every command says which run and which field that is. The evidence decides. Only if a file has the opposite verdict does the comparison stay open until somebody has cleared that up.

`transfer.json` has what the solver said about the 59 case files, so that anybody can read it and `transfer.py --check` can compare. If it says no about a case file, or nothing, no run for that file counts. If it says yes, the solver still has to say it again about each proof.

### No run gets lost

The ledger of a series, `attempts/candidate/SERIES.json`, has one row per run. But a ledger is made from the runs that somebody found, so it cannot say which ones are missing. Three other records can:

- **What was started.** Before a run starts, it gets a line in `attempts/candidate/SERIES.launches`. Each line has the digest of the one before it, so a line that is changed or taken out leaves a trace.
- **What was published.** `published/SERIES.json` lists the comparisons that somebody asked for, every run with its outcome and the digest of its packed file, and the commit that has these files. `frozen.json` has the digest of this inventory.
- **What was asked.** The frozen record names the comparisons that the series has to answer, from before its first run.

`python parity/candidate.py collect` puts new runs next to the ones on record. It takes nothing away. If a run is gone that was started or published, if one name stands for two different runs, or if a packed file has other bytes than on record, it says so and leaves the ledger alone. It never writes over an archive either: if something else is at the place of a new one, it stops and names the run. When something cuts it off, the old ledger is still there, and the next try uses the archives that it finds. Only one process at a time does this for a series. If nothing is left of a run but its line in the log, `collect --lost NAME` puts it on record as lost.

`python parity/candidate.py publish --series NAME --ledger-at COMMIT --packs-at COMMIT` writes the inventory and pins it. A later inventory of the same series can only add runs.

The packed files of a large series would make every clone slow, so they are on a branch of their own, `evidence/SERIES`. The inventory names that branch and its commit.

`plan.toml` names the current series. It has to agree with the checkout in everything: the source of the tool, the limits, the contracts and the programs. After a change of any of them none of its runs counts any more, not even if the new version checks them and accepts them. A new series begins, and the old one is closed. Its ledger never changes again, and `candidate.py run` refuses to add a run to it. Experiments go to the series `trial`, which nothing reports, but only if somebody asks for `--series trial`.

### Checking the runs again

`make parity-recheck` takes every run of every series, unpacks it into an empty folder, and checks everything afresh, as described above. First it prints the digests of the frozen record, the inventory and the ledger that it goes by. It wants every run in the inventory. If one is missing or differs, it names it and fails. If a packed file is not in this checkout, it comes from the commit in the inventory, and it has to have its digest there as well.

It also wants something to look at for every comparison that was asked for: at least one run whose end this check has just seen in complete evidence. That can be a proof, a difference, or a run that found no answer and is fully on record, for example because it was out of time. A line in the log, a lost run and the record of an earlier check are no such thing. If a comparison has nothing better, the check names it with all its runs, and fails. This says nothing about proofs: a series can be complete and have none.

A run stays what it was, but the rules can get stricter. So the version that checks does not have to be the one that ran:

    python parity/candidate.py check --series m3b --record

This judges the runs of the older series `m3b` by today's rules, and writes what it finds to `validated/`. For each run, that record names both sides: the commit and the source of the tool that made it, and the commit that checked it, with its versions of Python and of the packages. The old records stay as they were. A later check wants everything in such a record to come out again: the verdict, the claims and the numbers. If something does not, the check names it and fails. With `--record` it also writes a second file next to the first one, and says there what was wrong with the first, which stays as it is. The [results](../docs/parity.md) show for each older run what it said then and what holds today.

## The 16 runs of `s351-gcc`

The paper's checker ran out of time on this pair, so nothing obliges us to prove it. A proof exists all the same, and it is not an induction like the others. The contract allows the counts 0 to 15. Each of them sends both functions along one path from entry to return, whatever the arrays hold. The graph of the proof has one edge for each count, and an edge holds the two complete paths.

So 16 is the number of runs, and not of rounds. The scalar loop goes round once for each `i` in 0, 5, 10 and so on below `8 * count - 5`, and the loop with vectors does four rounds at once:

| Count | 0 | 1 | 2 | 3 | 7 | 14 | 15 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Rounds of the scalar loop | 0 | 1 | 3 | 4 | 11 | 22 | 23 |
| Rounds with vectors, and single rounds after them | 0 | 0 + 1 | 0 + 3 | 1 + 0 | 2 + 3 | 5 + 2 | 5 + 3 |

With a count of 15 the last `i` is 110. The checker asks the solver, once for every place where a path could turn off, whether an allowed count goes there, and the answer has to be no each time. `tests/test_parity_s351.py` takes out the run of each count in turn. Every time one of the questions gets the answer yes, with exactly that count. The same happens if the run for 15 loses the last round of its loop or its last block.

## What an entry of the ledger says besides

Four fields come from the evidence of a run, and no decision rests on them. `make parity-recheck` derives them again.

- `counters` has the sizes of the search and of the proof.
- `abstract operations` names those that a proof gives no meaning. All it knows is that equal operands give equal results. The list is empty for 57 of the 59 comparisons, so there each operation has its exact meaning. The two `s452` pairs have four floating-point operations on it.
- `kinds of facts` counts what the proof says at the places where it cuts the loops. `pending stores` means that memory is equal but for some bytes. Only `aplas17` needs that: one of its loops writes the sum in every round, and the other one keeps it in a register until the end.
- `never entered` lists blocks that are on no edge of the graph. The edges cover every run that the contract allows, so this code can never run. In 21 comparisons the optimized function has some. The compiler wrote it for cases that do not come up here, such as numbers that are left over after a vector loop, or a count that is too small for one. `tests/test_parity_paths.py` compares the list with the test runs of all 59. They enter every other block, and none of these.

## Vector instructions

`manifest.json` lists, for each function of the 59 comparisons, every form of instruction that uses a vector register, and how many of them compute several numbers at once. It takes them from the bytes of the pinned programs. The order below is the one in which the lifter learned the names. Each row adds some, and says how many of the TSVC comparisons then use no others.

| Names | of the 17 public ones | of all 56 |
| --- | ---: | ---: |
| `movdqa`, `paddd`, `movaps` | 9 | 19 |
| `pmulld` | 13 | 30 |
| `movdqu`, `movups`, `pshufd` | 17 | 42 |
| `movd` | 17 | 47 |
| `pcmpeqd`, `punpckhdq`, `punpckldq` | 17 | 50 |
| `pxor`, `psrldq`, `phaddd`, `movhlps` | 17 | 54 |
| `cvtsi2ss`, `mulss`, `addss`, `cvttss2si`, `xorps`, `cvtdq2ps`, `mulps`, `addps`, `cvttps2dq` | 17 | 56 |

These are counts of names in the code. They do not say what the tool can prove. In 48 of the 56 comparisons the optimized function computes several numbers at once.

## Five oddities

- The archived logs come from versions of the checker that were never published, and the oldest public version did not really compare memory at the end. `erratum.py` shows this on a small pair of programs. The pinned version is free of the flaw.
- `s127-llvm` counts as vectorized in Figure 10, but the archived listing has no vector instruction, and neither has our build.
- `s452-llvm` counts as vectorized, too. It does use vector registers, but only for one floating-point number at a time. `paper.json` keeps the paper's label for both, with a note.
- `vdotr` returns a sum, yet the authors' runs never compared it. The logs say so: their final condition lists `%rbx %rsp %rbp %r12 %r13 %r14 %r15` and memory, without `%rax`. `sum1d` has `%rax` on its list. `contracts.toml` keeps that difference.
- The authors' run script passes `--rodata` to a kernel on its list whatever the compiler.

The sources, the archive and `checker/inputs` are the work of the artifact's authors, under the [Apache License 2.0](sources/LICENSE) and the [copyright notices](sources/COPYRIGHT) that came with them. `strlen` is adapted from the GNU C Library.
