# Parity with the PLDI 2019 checker

This page is written by `parity/report.py` from recorded runs. Do not edit it. The same records are in [report.json](../parity/report.json).

- **InvVexAlign now:** 0 of 59 attempted, 0 proved, 59 pending.
- **InvVexAlign before this work:** proved 0 of these theorems. It proved `paper_example` under its old contract,
  which keeps the buffer away from the image of the program. The theorem has no such condition: B = 0x601038 and N = 1 is one of its inputs,
  and the old proof leaves it out. Its contracts could not state the other 58 at all.
- **The authors' checker, run here:** 44 of 59 attempted, 3 proved, 15 pending.

## The six decisions

Every gate is open. The program that decides them does not exist yet, and this page only says what is missing.

| Gate | What is missing |
| --- | --- |
| A, existing behaviour | its tests have to pass on the release |
| B, the 20 public comparisons | 20 of 20 comparisons have not been run |
| C, the 59 comparisons of the paper | 59 of 59 comparisons have not been run |
| D, everything that the original supports | 5 of 5 conditions have no test yet |
| E, wider coverage | 4 of 4 conditions have no test yet |
| R, reliability and maintenance | 18 of 134 conditions have no test yet |

The conditions are in [acceptance.toml](../parity/acceptance.toml), each with the tests that show it.

## Every comparison

*Paper* is Figure 10. *Authors' checker* is the public version of their tool, run here on one core for up to an hour with at most
12,000,000 KiB of address space. *Close to its memory limit* means that it crashed there without a reason, so the limit is only a guess.
*Before* is InvVexAlign at the start of this work. *Fixed arrays* means that its contracts had no way to speak of several arrays
at fixed addresses, and *reads anywhere* that they only allowed reads from a buffer.
*Now* is the present version. A proof counts if it is automatic, and if two fresh checks accept it.

The last two columns are claims of our own, and no theorem of the paper makes them. *Memory* says that every access stays in the memory
that the contract names, and that nothing faults. *Return* says that both functions return. *Open* is the number of obligations without
a proof. Such a gap is a gap in that claim. It says nothing against the theorem, which compares the results of runs that return.

| Comparison | Paper | Authors' checker | Before | Now | Memory | Return |
| --- | --- | --- | --- | --- | --- | --- |
| paper_example \* | proved | proved, 9 s | proved under the old contract | not run yet |  |  |
| strlen \* | proved | proved, 5 min | cannot state it: reads anywhere | not run yet |  |  |
| aplas17 \* | proved | proved, 8 min | cannot state it: fixed arrays | not run yet |  |  |
| s000-gcc \* | proved | crashed close to its memory limit, 9 min | cannot state it: fixed arrays | not run yet |  |  |
| s000-llvm \* | proved | crashed close to its memory limit, 14 min | cannot state it: fixed arrays | not run yet |  |  |
| s1112-gcc \* | proved | crashed close to its memory limit, 14 min | cannot state it: fixed arrays | not run yet |  |  |
| s1112-llvm | proved | crashed close to its memory limit, 9 min | cannot state it: fixed arrays | not run yet |  |  |
| s112-gcc | proved | crashed close to its memory limit, 20 min | cannot state it: fixed arrays | not run yet |  |  |
| s112-llvm | proved | crashed close to its memory limit, 4 min | cannot state it: fixed arrays | not run yet |  |  |
| s121-gcc \* | proved | out of memory, 6 min | cannot state it: fixed arrays | not run yet |  |  |
| s121-llvm \* | proved | crashed close to its memory limit, 41 min | cannot state it: fixed arrays | not run yet |  |  |
| s1221-gcc \* | proved | crashed close to its memory limit, 8 min | cannot state it: fixed arrays | not run yet |  |  |
| s1221-llvm \* | proved | crashed close to its memory limit, 10 min | cannot state it: fixed arrays | not run yet |  |  |
| s122-gcc | proved | crashed close to its memory limit, 14 min | cannot state it: fixed arrays | not run yet |  |  |
| s122-llvm | proved | crashed close to its memory limit, 13 min | cannot state it: fixed arrays | not run yet |  |  |
| s1251-gcc \* | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| s1251-llvm | proved | out of memory, 15 min | cannot state it: fixed arrays | not run yet |  |  |
| s127-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| s127-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| s1281-gcc | proved | crashed close to its memory limit, 15 min | cannot state it: fixed arrays | not run yet |  |  |
| s1281-llvm | proved | crashed close to its memory limit, 18 min | cannot state it: fixed arrays | not run yet |  |  |
| s1351-gcc \* | proved | crashed close to its memory limit, 8 min | cannot state it: fixed arrays | not run yet |  |  |
| s1351-llvm \* | proved | crashed close to its memory limit, 34 min | cannot state it: fixed arrays | not run yet |  |  |
| s162-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| s162-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| s173-gcc \* | proved | crashed close to its memory limit, 8 min | cannot state it: fixed arrays | not run yet |  |  |
| s173-llvm | proved | crashed close to its memory limit, 10 min | cannot state it: fixed arrays | not run yet |  |  |
| s176-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| s176-llvm | proved | out of memory, 10 min | cannot state it: fixed arrays | not run yet |  |  |
| s2244-gcc \* | proved | crashed close to its memory limit, 10 min | cannot state it: fixed arrays | not run yet |  |  |
| s2244-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| s243-gcc | proved | crashed close to its memory limit, 5 min | cannot state it: fixed arrays | not run yet |  |  |
| s243-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| s251-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| s251-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| s3251-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| s3251-llvm | proved | crashed close to its memory limit, 15 min | cannot state it: fixed arrays | not run yet |  |  |
| s351-gcc | timed out | crashed, 28 min | cannot state it: fixed arrays | not run yet |  |  |
| s351-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| s452-gcc | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| s452-llvm | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| s453-gcc | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| s453-llvm | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| sum1d-gcc | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| sum1d-llvm | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| vdotr-gcc | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| vdotr-llvm | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| vpvpv-gcc \* | proved | out of memory, 9 min | cannot state it: fixed arrays | not run yet |  |  |
| vpvpv-llvm | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| vpv-gcc \* | proved | crashed close to its memory limit, 6 min | cannot state it: fixed arrays | not run yet |  |  |
| vpv-llvm | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| vpvts-gcc | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| vpvts-llvm | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| vpvtv-gcc \* | proved | crashed close to its memory limit, 7 min | cannot state it: fixed arrays | not run yet |  |  |
| vpvtv-llvm | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| vtv-gcc \* | proved | no answer in time, 60 min | cannot state it: fixed arrays | not run yet |  |  |
| vtv-llvm | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |
| vtvtv-gcc \* | proved | crashed close to its memory limit, 6 min | cannot state it: fixed arrays | not run yet |  |  |
| vtvtv-llvm | proved | not run yet | cannot state it: fixed arrays | not run yet |  |  |

\* one of the authors' 20 public comparisons.

## Every run of InvVexAlign

The series is `m4b`. Before its first run, a file in `parity/series` said what each run has to be: the comparison and its
contract, the two programs, the source of the tool, the solver, the limits and the whole command. `parity/judge.py` holds every run against that
file, and lets two new processes check the evidence, one without any installed package and one from the programs themselves.
It believes nothing that a run says about itself. `make parity-recheck` repeats all of this from the packed files.
`parity/history.py` knows every run that was started or published, so none of them can disappear from this list.

There is no run yet.

## Runs of earlier versions

These runs belong to earlier series. Since then the tool or its plan has changed. They stay as they were, and none counts in the tables above. *It
said* is only what the run itself put on record on that day. *Today's check* comes from two new processes with today's rules, which start from the
packed file.

**`m3`**, run by commit d9bf3bb2a977, published in 61b8c05b7389. Nobody has checked it by today's rules yet.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261229T105418Z-s000-gcc-wrong-lane-m3` | DIFFERENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T105428Z-s000-gcc-m3` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |

**`m3b`**, run by commit e786493ff5f2, published in 61b8c05b7389. Nobody has checked it by today's rules yet.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261229T123341Z-s000-gcc-wrong-lane-m3b` | DIFFERENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T123357Z-s000-gcc-m3b` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |

**`m3c`**, run by commit f67422f6f1df, published in 28a84674bb5d. Nobody has checked it by today's rules yet.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261229T211708Z-s000-gcc-m3c` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T211723Z-s000-gcc-wrong-lane-m3c` | DIFFERENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |

**`m4`**, run by commit 80d92fc96523, published in 68883db19e65. Nobody has checked it by today's rules yet.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261229T145727Z-s000-gcc-wrong-lane-m4` | DIFFERENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T145737Z-s000-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T145749Z-paper_example-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T145825Z-strlen-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T145839Z-aplas17-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T145904Z-s000-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T145915Z-s1112-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T145927Z-s1112-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T145938Z-s112-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T145953Z-s112-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150012Z-s121-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150025Z-s121-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150038Z-s1221-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150049Z-s1221-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150100Z-s122-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150115Z-s122-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150132Z-s1251-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150147Z-s1251-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150206Z-s127-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150221Z-s127-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150237Z-s1281-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150255Z-s1281-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150313Z-s1351-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150326Z-s1351-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150341Z-s162-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150353Z-s162-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150407Z-s173-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150418Z-s173-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150430Z-s176-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150535Z-s176-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150608Z-s2244-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150622Z-s2244-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150641Z-s243-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150707Z-s243-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150725Z-s251-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150739Z-s251-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150752Z-s3251-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150814Z-s3251-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T150842Z-s351-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151217Z-s351-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151228Z-s452-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151242Z-s452-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151303Z-s453-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151315Z-s453-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151334Z-sum1d-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151344Z-sum1d-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151354Z-vdotr-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151404Z-vdotr-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151414Z-vpvpv-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151426Z-vpvpv-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151437Z-vpv-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151447Z-vpv-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151458Z-vpvts-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151510Z-vpvts-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151522Z-vpvtv-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151533Z-vpvtv-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151545Z-vtv-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151557Z-vtv-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151607Z-vtvtv-gcc-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151618Z-vtvtv-llvm-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151633Z-vdotr-gcc-sum-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151644Z-vdotr-gcc-wrong-sum-m4` | DIFFERENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151649Z-vdotr-llvm-sum-m4` | EQUIVALENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |
| `20261229T151659Z-vdotr-llvm-wrong-sum-m4` | DIFFERENT | unchecked: nobody has checked it by today's rules. `candidate.py check --record` does |

## What the archived logs show

The authors published the logs of 57 runs, and 56 end with *Equivalent: yes*.
They identify the programs, and `parity/manifest.json` compares our binaries with them.
They are weaker evidence for the outcome. In April 2020 the authors fixed a flaw:
with it, the final comparison of memory compared the two *initial* memories.
The versions that made 56 of these logs were never published, and the oldest public version has the flaw.
So nobody can tell whether these runs compared memory. The runs in the table above use the fixed version.
[erratum.py](../parity/erratum.py) shows the difference on a small pair of programs.

## What the proofs of the authors' checker show

"Equivalent: yes" is only the last line of a log. `parity/success.py` follows the whole log: the alignment that it ends with, whether every
edge leads through the two programs, whether the entry and the exit say what the theorem says, and whether the solver said yes to
every step. The tool goes on without a yes in two cases, after an error of its solver, and when a fact takes the place of a failed one.
*Open* counts these steps. *Seed* is the one that the tool chose, as it was asked to.

| Launch | Nodes | Edges | Steps | Open | Seed |
| --- | ---: | ---: | ---: | ---: | ---: |
| `20261228T124103Z-paper_example-main` | 4 | 11 | 128 | 0 | 18446744073705752361 |
| `20261228T124114Z-strlen-main` | 44 | 452 | 1056 | 0 | 18446744073709551524 |
| `20261228T124612Z-aplas17-main` | 4 | 15 | 412 | 0 | 18446744073709551494 |

## Every launch of the authors' checker

Only the series `main` counts. The *early* launches came before the limits were enforced and recorded,
and the *trial* ones tested the recording itself.

Of these launches, 58 name version 1 of the contracts. Today's is version 2. The two differ in what they say
about addresses. The rule about addresses was wrong. It said that no load is restricted. In their tool every access is. These are words about that tool, and they do not steer it.
The programs, the lists of registers, the conditions, the settings and so the command are the same in both versions.
`parity/checker.py` compares each of them with what the run was asked, so these runs answer today's question.

| Launch | How it ended | Peak resident memory |
| --- | --- | ---: |
| `20261228T104841Z-paper_example-early` | proved, 9 s | 81 MiB |
| `20261228T104850Z-strlen-early-7GB` | out of memory, 28 s | 6,642 MiB |
| `20261228T104918Z-aplas17-early` | proved, 8 min | 4,823 MiB |
| `20261228T105734Z-vpv-gcc-early-7GB` | crashed close to its memory limit, 4 min | 6,648 MiB |
| `20261228T110218Z-s000-gcc-early-12GB` | crashed close to its memory limit, 6 min | 11,528 MiB |
| `20261228T110815Z-strlen-early-12GB` | proved, 5 min | 9,501 MiB |
| `20261228T111425Z-vpv-gcc-early-24GB` | proved, 13 min | 14,619 MiB |
| `20261228T112729Z-s000-gcc-early-24GB` | cut off |  |
| `20261228T123917Z-paper_example-trial` | records do not fit |  |
| `20261228T123944Z-paper_example-trial` | records do not fit |  |
| `20261228T124018Z-paper_example-trial` | records do not fit |  |
| `20261228T124030Z-paper_example-trial` | no answer in time, 3 s | 66 MiB |
| `20261228T124045Z-paper_example-trial` | no answer in time, 3 s | 65 MiB |
| `20261228T124103Z-paper_example-main` | proved, 9 s | 200 MiB |
| `20261228T124114Z-strlen-main` | proved, 5 min | 9,509 MiB |
| `20261228T124612Z-aplas17-main` | proved, 8 min | 4,902 MiB |
| `20261228T125359Z-s000-gcc-main` | crashed close to its memory limit, 9 min | 11,537 MiB |
| `20261228T130321Z-s000-llvm-main` | crashed close to its memory limit, 14 min | 11,538 MiB |
| `20261228T131706Z-s1112-gcc-main` | crashed close to its memory limit, 14 min | 11,538 MiB |
| `20261228T133130Z-s121-gcc-main` | out of memory, 6 min | 11,539 MiB |
| `20261228T133742Z-s121-llvm-main` | crashed close to its memory limit, 41 min | 11,537 MiB |
| `20261228T141827Z-s1221-gcc-main` | crashed close to its memory limit, 8 min | 11,537 MiB |
| `20261228T142630Z-s1221-llvm-main` | crashed close to its memory limit, 10 min | 11,538 MiB |
| `20261228T143603Z-s1251-gcc-main` | no answer in time, 60 min | 10,020 MiB |
| `20261228T153609Z-s1351-gcc-main` | crashed close to its memory limit, 8 min | 11,534 MiB |
| `20261228T154438Z-s1351-llvm-main` | crashed close to its memory limit, 34 min | 11,534 MiB |
| `20261228T161844Z-s173-gcc-main` | crashed close to its memory limit, 8 min | 11,535 MiB |
| `20261228T162717Z-s2244-gcc-main` | crashed close to its memory limit, 10 min | 11,532 MiB |
| `20261228T163659Z-vpv-gcc-main` | crashed close to its memory limit, 6 min | 11,532 MiB |
| `20261228T164302Z-vpvpv-gcc-main` | out of memory, 9 min | 11,534 MiB |
| `20261228T165141Z-vpvtv-gcc-main` | crashed close to its memory limit, 7 min | 11,535 MiB |
| `20261228T165914Z-vtv-gcc-main` | no answer in time, 60 min | 11,302 MiB |
| `20261228T175921Z-vtvtv-gcc-main` | crashed close to its memory limit, 6 min | 11,533 MiB |
| `20261228T180455Z-s1112-llvm-main` | crashed close to its memory limit, 9 min | 11,531 MiB |
| `20261228T181405Z-s112-gcc-main` | crashed close to its memory limit, 20 min | 11,534 MiB |
| `20261228T183422Z-s112-llvm-main` | crashed close to its memory limit, 4 min | 11,531 MiB |
| `20261228T183855Z-s122-gcc-main` | crashed close to its memory limit, 14 min | 11,530 MiB |
| `20261228T185252Z-s122-llvm-main` | crashed close to its memory limit, 13 min | 11,531 MiB |
| `20261228T190527Z-s1251-llvm-main` | out of memory, 15 min | 11,533 MiB |
| `20261228T192047Z-s127-gcc-main` | no answer in time, 60 min | 4,335 MiB |
| `20261228T202049Z-s127-llvm-main` | no answer in time, 60 min | 10,142 MiB |
| `20261228T212056Z-s1281-gcc-main` | crashed close to its memory limit, 15 min | 11,535 MiB |
| `20261228T213531Z-s1281-llvm-main` | crashed close to its memory limit, 18 min | 11,534 MiB |
| `20261228T215333Z-s162-gcc-main` | no answer in time, 60 min | 5,892 MiB |
| `20261228T225337Z-s162-llvm-main` | cut off |  |
| `20261228T233802Z-s162-llvm-main` | no answer in time, 60 min | 4,758 MiB |
| `20261229T003821Z-s173-llvm-main` | crashed close to its memory limit, 10 min | 11,535 MiB |
| `20261229T004846Z-s176-gcc-main` | no answer in time, 60 min | 2,600 MiB |
| `20261229T014851Z-s176-llvm-main` | out of memory, 10 min | 11,524 MiB |
| `20261229T015916Z-s2244-llvm-main` | no answer in time, 60 min | 11,027 MiB |
| `20261229T025920Z-s243-gcc-main` | crashed close to its memory limit, 5 min | 11,533 MiB |
| `20261229T030419Z-s243-llvm-main` | no answer in time, 60 min | 5,837 MiB |
| `20261229T040426Z-s251-gcc-main` | no answer in time, 60 min | 9,964 MiB |
| `20261229T050432Z-s251-llvm-main` | no answer in time, 60 min | 8,796 MiB |
| `20261229T060436Z-s3251-gcc-main` | no answer in time, 60 min | 7,770 MiB |
| `20261229T070444Z-s3251-llvm-main` | crashed close to its memory limit, 15 min | 11,533 MiB |
| `20261229T071937Z-s351-gcc-main` | crashed, 28 min | 7,587 MiB |
| `20261229T074719Z-s351-llvm-main` | no answer in time, 60 min | 4,699 MiB |
