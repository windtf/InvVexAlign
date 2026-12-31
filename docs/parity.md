# Parity with the PLDI 2019 checker

This page is written by `parity/report.py` from recorded runs. Do not edit it. The same records are in [report.json](../parity/report.json).

- **InvVexAlign now:** 59 of 59 attempted, 59 proved, 0 pending.
  In 57 of these proofs, both functions also stay in the memory of their contract. This is open for `strlen` and `s122-llvm`.
  In 58 of these proofs, both functions also always return. This is open for `strlen`.
  In 57 of these proofs, every operation has its exact meaning.
  `s452-gcc` and `s452-llvm` compute with floating-point numbers. There a proof only knows that equal operands give equal results,
  as in the authors' tool.
- **InvVexAlign before this work:** proved 0 of these theorems. It proved `paper_example` under its old contract,
  which keeps the buffer away from the image of the program. The theorem has no such condition: B = 0x601038 and N = 1 is one of its inputs,
  and the old proof leaves it out. Its contracts could not state the other 58 at all.
- **The authors' checker, run here:** 59 of 59 attempted, 3 proved, 0 pending.
  How the other 56 ended: *crashed close to its memory limit* 33, *no answer in time* 18, *out of memory* 4, *crashed* 1.

## The six decisions

Every gate is open. The program that decides them does not exist yet, and this page only says what is missing.

| Gate | What is missing |
| --- | --- |
| A, existing behaviour | its tests have to pass on the release |
| B, the 20 public comparisons | its tests have to pass on the release |
| C, the 59 comparisons of the paper | its tests have to pass on the release |
| D, everything that the original supports | 5 of 5 conditions have no test yet |
| E, wider coverage | 4 of 4 conditions have no test yet |
| R, reliability and maintenance | 17 of 134 conditions have no test yet |

The conditions are in [acceptance.toml](../parity/acceptance.toml), each with the tests that show it.

## Every comparison

*Paper* is Figure 10. *Authors' checker* is the public version of their tool, run here on one core for up to an hour with at most
12,000,000 KiB of address space. *Close to its memory limit* means that it crashed there without a reason, so the limit is only a guess.
*Before* is InvVexAlign at the start of this work. *Fixed arrays* means that its contracts had no way to speak of several arrays
at fixed addresses, and *reads anywhere* that they only allowed reads from a buffer.
*Now* is the present version. A proof counts if it is automatic, if two fresh checks accept it, and if the solver has just said that
the authors' claim follows from it.

The last two columns are claims of our own, and no theorem of the paper makes them. *Memory* says that every access stays in the memory
that the contract names, and that nothing faults. *Return* says that both functions return. *Open* is the number of obligations without
a proof. Such a gap is a gap in that claim. It says nothing against the theorem, which compares the results of runs that return.

| Comparison | Paper | Authors' checker | Before | Now | Memory | Return |
| --- | --- | --- | --- | --- | --- | --- |
| paper_example \* | proved | proved, 9 s | proved under the old contract | proved, 13 s | yes | yes |
| strlen \* | proved | proved, 5 min | cannot state it: reads anywhere | proved, 11 s | open: 27 | open: 2 |
| aplas17 \* | proved | proved, 8 min | cannot state it: fixed arrays | proved, 23 s | yes | yes |
| s000-gcc \* | proved | crashed close to its memory limit, 9 min | cannot state it: fixed arrays | proved, 12 s | yes | yes |
| s000-llvm \* | proved | crashed close to its memory limit, 14 min | cannot state it: fixed arrays | proved, 8 s | yes | yes |
| s1112-gcc \* | proved | crashed close to its memory limit, 14 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| s1112-llvm | proved | crashed close to its memory limit, 9 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| s112-gcc | proved | crashed close to its memory limit, 20 min | cannot state it: fixed arrays | proved, 11 s | yes | yes |
| s112-llvm | proved | crashed close to its memory limit, 4 min | cannot state it: fixed arrays | proved, 17 s | yes | yes |
| s121-gcc \* | proved | out of memory, 6 min | cannot state it: fixed arrays | proved, 10 s | yes | yes |
| s121-llvm \* | proved | crashed close to its memory limit, 41 min | cannot state it: fixed arrays | proved, 12 s | yes | yes |
| s1221-gcc \* | proved | crashed close to its memory limit, 8 min | cannot state it: fixed arrays | proved, 12 s | yes | yes |
| s1221-llvm \* | proved | crashed close to its memory limit, 10 min | cannot state it: fixed arrays | proved, 10 s | yes | yes |
| s122-gcc | proved | crashed close to its memory limit, 14 min | cannot state it: fixed arrays | proved, 13 s | yes | yes |
| s122-llvm | proved | crashed close to its memory limit, 13 min | cannot state it: fixed arrays | proved, 17 s | open: 6 | yes |
| s1251-gcc \* | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 13 s | yes | yes |
| s1251-llvm | proved | out of memory, 15 min | cannot state it: fixed arrays | proved, 15 s | yes | yes |
| s127-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 10 s | yes | yes |
| s127-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 13 s | yes | yes |
| s1281-gcc | proved | crashed close to its memory limit, 15 min | cannot state it: fixed arrays | proved, 12 s | yes | yes |
| s1281-llvm | proved | crashed close to its memory limit, 18 min | cannot state it: fixed arrays | proved, 14 s | yes | yes |
| s1351-gcc \* | proved | crashed close to its memory limit, 8 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| s1351-llvm \* | proved | crashed close to its memory limit, 34 min | cannot state it: fixed arrays | proved, 10 s | yes | yes |
| s162-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 10 s | yes | yes |
| s162-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 12 s | yes | yes |
| s173-gcc \* | proved | crashed close to its memory limit, 8 min | cannot state it: fixed arrays | proved, 8 s | yes | yes |
| s173-llvm | proved | crashed close to its memory limit, 10 min | cannot state it: fixed arrays | proved, 10 s | yes | yes |
| s176-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 49 s | yes | yes |
| s176-llvm | proved | out of memory, 10 min | cannot state it: fixed arrays | proved, 27 s | yes | yes |
| s2244-gcc \* | proved | crashed close to its memory limit, 10 min | cannot state it: fixed arrays | proved, 11 s | yes | yes |
| s2244-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 12 s | yes | yes |
| s243-gcc | proved | crashed close to its memory limit, 5 min | cannot state it: fixed arrays | proved, 23 s | yes | yes |
| s243-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 14 s | yes | yes |
| s251-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| s251-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| s3251-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 18 s | yes | yes |
| s3251-llvm | proved | crashed close to its memory limit, 15 min | cannot state it: fixed arrays | proved, 23 s | yes | yes |
| s351-gcc | timed out | crashed, 28 min | cannot state it: fixed arrays | proved, 3 min | yes | yes |
| s351-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 8 s | yes | yes |
| s452-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 13 s | yes | yes |
| s452-llvm | proved | crashed close to its memory limit, 9 min | cannot state it: fixed arrays | proved, 20 s | yes | yes |
| s453-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 14 s | yes | yes |
| s453-llvm | proved | crashed close to its memory limit, 13 min | cannot state it: fixed arrays | proved, 19 s | yes | yes |
| sum1d-gcc | proved | crashed close to its memory limit, 15 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| sum1d-llvm | proved | crashed close to its memory limit, 12 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| vdotr-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 8 s | yes | yes |
| vdotr-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| vpvpv-gcc \* | proved | out of memory, 9 min | cannot state it: fixed arrays | proved, 10 s | yes | yes |
| vpvpv-llvm | proved | crashed close to its memory limit, 22 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| vpv-gcc \* | proved | crashed close to its memory limit, 6 min | cannot state it: fixed arrays | proved, 10 s | yes | yes |
| vpv-llvm | proved | crashed close to its memory limit, 16 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| vpvts-gcc | proved | crashed close to its memory limit, 13 min | cannot state it: fixed arrays | proved, 11 s | yes | yes |
| vpvts-llvm | proved | crashed close to its memory limit, 48 min | cannot state it: fixed arrays | proved, 8 s | yes | yes |
| vpvtv-gcc \* | proved | crashed close to its memory limit, 7 min | cannot state it: fixed arrays | proved, 10 s | yes | yes |
| vpvtv-llvm | proved | crashed close to its memory limit, 21 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| vtv-gcc \* | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| vtv-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 8 s | yes | yes |
| vtvtv-gcc \* | proved | crashed close to its memory limit, 6 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| vtvtv-llvm | proved | crashed close to its memory limit, 33 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |

\* one of the authors' 20 public comparisons.

## Every run of InvVexAlign

The series is `m4c`. Before its first run, a file in `parity/series` said what each run has to be: the comparison and its
contract, the two programs, the source of the tool, the solver, the limits and the whole command. `parity/judge.py` holds every run against that
file, and lets two new processes check the evidence, one without any installed package and one from the programs themselves.
It believes nothing that a run says about itself. This page was written from the packed files, and each of them was judged once more for it.
What earlier checks have found stands in `parity/validated`. It is only compared with that, and gives no run any credit.
`parity/history.py` knows every run that was started or published, so none of them can disappear from this list.

| Run | Answer | Obligations | Time | Counts |
| --- | --- | ---: | ---: | --- |
| `20261230T124903Z-paper_example-m4c` | EQUIVALENT | 108 | 13 s | yes |
| `20261230T124934Z-strlen-m4c` | EQUIVALENT | 284 | 11 s | yes |
| `20261230T124949Z-aplas17-m4c` | EQUIVALENT | 152 | 23 s | yes |
| `20261230T125017Z-s000-gcc-m4c` | EQUIVALENT | 86 | 12 s | yes |
| `20261230T125032Z-s000-llvm-m4c` | EQUIVALENT | 111 | 8 s | yes |
| `20261230T125043Z-s1112-gcc-m4c` | EQUIVALENT | 86 | 9 s | yes |
| `20261230T125055Z-s1112-llvm-m4c` | EQUIVALENT | 109 | 9 s | yes |
| `20261230T125108Z-s112-gcc-m4c` | EQUIVALENT | 121 | 11 s | yes |
| `20261230T125123Z-s112-llvm-m4c` | EQUIVALENT | 69 | 17 s | yes |
| `20261230T125142Z-s121-gcc-m4c` | EQUIVALENT | 115 | 10 s | yes |
| `20261230T125156Z-s121-llvm-m4c` | EQUIVALENT | 162 | 12 s | yes |
| `20261230T125212Z-s1221-gcc-m4c` | EQUIVALENT | 93 | 12 s | yes |
| `20261230T125227Z-s1221-llvm-m4c` | EQUIVALENT | 97 | 10 s | yes |
| `20261230T125240Z-s122-gcc-m4c` | EQUIVALENT | 152 | 13 s | yes |
| `20261230T125258Z-s122-llvm-m4c` | EQUIVALENT | 71 | 17 s | yes |
| `20261230T125318Z-s1251-gcc-m4c` | EQUIVALENT | 108 | 13 s | yes |
| `20261230T125334Z-s1251-llvm-m4c` | EQUIVALENT | 121 | 15 s | yes |
| `20261230T125353Z-s127-gcc-m4c` | EQUIVALENT | 208 | 10 s | yes |
| `20261230T125407Z-s127-llvm-m4c` | EQUIVALENT | 75 | 13 s | yes |
| `20261230T125423Z-s1281-gcc-m4c` | EQUIVALENT | 116 | 12 s | yes |
| `20261230T125438Z-s1281-llvm-m4c` | EQUIVALENT | 129 | 14 s | yes |
| `20261230T125455Z-s1351-gcc-m4c` | EQUIVALENT | 84 | 9 s | yes |
| `20261230T125507Z-s1351-llvm-m4c` | EQUIVALENT | 119 | 10 s | yes |
| `20261230T125521Z-s162-gcc-m4c` | EQUIVALENT | 127 | 10 s | yes |
| `20261230T125534Z-s162-llvm-m4c` | EQUIVALENT | 176 | 12 s | yes |
| `20261230T125550Z-s173-gcc-m4c` | EQUIVALENT | 143 | 8 s | yes |
| `20261230T125601Z-s173-llvm-m4c` | EQUIVALENT | 123 | 10 s | yes |
| `20261230T125615Z-s176-gcc-m4c` | EQUIVALENT | 677 | 49 s | yes |
| `20261230T125718Z-s176-llvm-m4c` | EQUIVALENT | 116 | 27 s | yes |
| `20261230T125749Z-s2244-gcc-m4c` | EQUIVALENT | 139 | 11 s | yes |
| `20261230T125804Z-s2244-llvm-m4c` | EQUIVALENT | 192 | 12 s | yes |
| `20261230T125820Z-s243-gcc-m4c` | EQUIVALENT | 77 | 23 s | yes |
| `20261230T125845Z-s243-llvm-m4c` | EQUIVALENT | 165 | 14 s | yes |
| `20261230T125904Z-s251-gcc-m4c` | EQUIVALENT | 90 | 9 s | yes |
| `20261230T125916Z-s251-llvm-m4c` | EQUIVALENT | 127 | 9 s | yes |
| `20261230T125929Z-s3251-gcc-m4c` | EQUIVALENT | 184 | 18 s | yes |
| `20261230T125952Z-s3251-llvm-m4c` | EQUIVALENT | 79 | 23 s | yes |
| `20261230T130019Z-s351-gcc-m4c` | EQUIVALENT | 1146 | 205 s | yes |
| `20261230T130408Z-s351-llvm-m4c` | EQUIVALENT | 100 | 8 s | yes |
| `20261230T130418Z-s452-gcc-m4c` | EQUIVALENT | 108 | 13 s | yes |
| `20261230T130435Z-s452-llvm-m4c` | EQUIVALENT | 65 | 20 s | yes |
| `20261230T130458Z-s453-gcc-m4c` | EQUIVALENT | 104 | 14 s | yes |
| `20261230T130515Z-s453-llvm-m4c` | EQUIVALENT | 69 | 19 s | yes |
| `20261230T130538Z-sum1d-gcc-m4c` | EQUIVALENT | 62 | 9 s | yes |
| `20261230T130550Z-sum1d-llvm-m4c` | EQUIVALENT | 83 | 9 s | yes |
| `20261230T130602Z-vdotr-gcc-m4c` | EQUIVALENT | 66 | 8 s | yes |
| `20261230T130613Z-vdotr-llvm-m4c` | EQUIVALENT | 91 | 7 s | yes |
| `20261230T130624Z-vpvpv-gcc-m4c` | EQUIVALENT | 90 | 10 s | yes |
| `20261230T130637Z-vpvpv-llvm-m4c` | EQUIVALENT | 127 | 9 s | yes |
| `20261230T130650Z-vpv-gcc-m4c` | EQUIVALENT | 84 | 10 s | yes |
| `20261230T130703Z-vpv-llvm-m4c` | EQUIVALENT | 115 | 9 s | yes |
| `20261230T130716Z-vpvts-gcc-m4c` | EQUIVALENT | 100 | 11 s | yes |
| `20261230T130730Z-vpvts-llvm-m4c` | EQUIVALENT | 123 | 8 s | yes |
| `20261230T130743Z-vpvtv-gcc-m4c` | EQUIVALENT | 90 | 10 s | yes |
| `20261230T130756Z-vpvtv-llvm-m4c` | EQUIVALENT | 127 | 9 s | yes |
| `20261230T130809Z-vtv-gcc-m4c` | EQUIVALENT | 84 | 9 s | yes |
| `20261230T130822Z-vtv-llvm-m4c` | EQUIVALENT | 115 | 8 s | yes |
| `20261230T130834Z-vtvtv-gcc-m4c` | EQUIVALENT | 90 | 9 s | yes |
| `20261230T130846Z-vtvtv-llvm-m4c` | EQUIVALENT | 127 | 9 s | yes |
| `20261230T130900Z-s000-gcc-wrong-lane-m4c` | DIFFERENT | 7 | 5 s | yes |
| `20261230T130909Z-vdotr-gcc-sum-m4c` | EQUIVALENT | 72 | 13 s | yes |
| `20261230T130926Z-vdotr-llvm-sum-m4c` | EQUIVALENT | 97 | 8 s | yes |
| `20261230T130938Z-vdotr-gcc-wrong-sum-m4c` | DIFFERENT | 7 | 3 s | yes |
| `20261230T130944Z-vdotr-llvm-wrong-sum-m4c` | DIFFERENT | 10 | 4 s | yes |

Proofs that count: `paper_example`, `strlen`, `aplas17`, `s000-gcc`, `s000-llvm`, `s1112-gcc`, `s1112-llvm`, `s112-gcc`, `s112-llvm`, `s121-gcc`, `s121-llvm`, `s1221-gcc`, `s1221-llvm`, `s122-gcc`, `s122-llvm`, `s1251-gcc`, `s1251-llvm`, `s127-gcc`, `s127-llvm`, `s1281-gcc`, `s1281-llvm`, `s1351-gcc`, `s1351-llvm`, `s162-gcc`, `s162-llvm`, `s173-gcc`, `s173-llvm`, `s176-gcc`, `s176-llvm`, `s2244-gcc`, `s2244-llvm`, `s243-gcc`, `s243-llvm`, `s251-gcc`, `s251-llvm`, `s3251-gcc`, `s3251-llvm`, `s351-gcc`, `s351-llvm`, `s452-gcc`, `s452-llvm`, `s453-gcc`, `s453-llvm`, `sum1d-gcc`, `sum1d-llvm`, `vdotr-gcc`, `vdotr-llvm`, `vpvpv-gcc`, `vpvpv-llvm`, `vpv-gcc`, `vpv-llvm`, `vpvts-gcc`, `vpvts-llvm`, `vpvtv-gcc`, `vpvtv-llvm`, `vtv-gcc`, `vtv-llvm`, `vtvtv-gcc`, `vtvtv-llvm`, `vdotr-gcc-sum`, `vdotr-llvm-sum`.
Mistakes that were found and confirmed on both programs: `s000-gcc-wrong-lane`, `vdotr-gcc-wrong-sum`, `vdotr-llvm-wrong-sum`.

## Runs of earlier versions

These runs belong to earlier series. Since then the tool or its plan has changed. They stay as they were, and none counts in the tables above. *It
said* is only what the run itself put on record on that day. *Today's check* comes from two new processes with today's rules, which started from the
packed file when this page was written.

**`m3`**, run by commit d9bf3bb2a977, published in 61b8c05b7389. Checked again on 2026-12-30 by commit f0c6650ce392, with the rules 8a503105175d.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261229T105418Z-s000-gcc-wrong-lane-m3` | DIFFERENT | holds, DIFFERENT |
| `20261229T105428Z-s000-gcc-m3` | EQUIVALENT | holds, EQUIVALENT |

**`m3b`**, run by commit e786493ff5f2, published in 61b8c05b7389. Checked again on 2026-12-30 by commit f0c6650ce392, with the rules 8a503105175d.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261229T123341Z-s000-gcc-wrong-lane-m3b` | DIFFERENT | holds, DIFFERENT |
| `20261229T123357Z-s000-gcc-m3b` | EQUIVALENT | holds, EQUIVALENT |

**`m3c`**, run by commit f67422f6f1df, published in 28a84674bb5d. Checked again on 2026-12-30 by commit f0c6650ce392, with the rules 8a503105175d.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261229T211708Z-s000-gcc-m3c` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T211723Z-s000-gcc-wrong-lane-m3c` | DIFFERENT | holds, DIFFERENT |

**`m3d`**, run by commit d4869922e802, published in ba62ca39fafe. Checked again on 2026-12-30 by commit f0c6650ce392, with the rules 8a503105175d.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261230T081658Z-s000-gcc-m3d` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T081710Z-s000-gcc-wrong-lane-m3d` | DIFFERENT | holds, DIFFERENT |

**`m3e`**, run by commit 2acc7b68ef07, published in 1f829e62d562. Checked again on 2026-12-30 by commit f0c6650ce392, with the rules 8a503105175d.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261230T102224Z-s000-gcc-m3e` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T102242Z-s000-gcc-wrong-lane-m3e` | DIFFERENT | holds, DIFFERENT |

**`m4`**, run by commit 80d92fc96523, published in 68883db19e65. Checked again on 2026-12-30 by commit f0c6650ce392, with the rules 8a503105175d.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261229T145727Z-s000-gcc-wrong-lane-m4` | DIFFERENT | holds, DIFFERENT |
| `20261229T145737Z-s000-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T145749Z-paper_example-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T145825Z-strlen-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T145839Z-aplas17-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T145904Z-s000-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T145915Z-s1112-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T145927Z-s1112-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T145938Z-s112-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T145953Z-s112-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150012Z-s121-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150025Z-s121-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150038Z-s1221-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150049Z-s1221-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150100Z-s122-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150115Z-s122-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150132Z-s1251-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150147Z-s1251-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150206Z-s127-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150221Z-s127-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150237Z-s1281-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150255Z-s1281-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150313Z-s1351-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150326Z-s1351-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150341Z-s162-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150353Z-s162-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150407Z-s173-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150418Z-s173-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150430Z-s176-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150535Z-s176-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150608Z-s2244-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150622Z-s2244-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150641Z-s243-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150707Z-s243-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150725Z-s251-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150739Z-s251-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150752Z-s3251-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150814Z-s3251-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T150842Z-s351-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151217Z-s351-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151228Z-s452-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151242Z-s452-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151303Z-s453-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151315Z-s453-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151334Z-sum1d-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151344Z-sum1d-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151354Z-vdotr-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151404Z-vdotr-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151414Z-vpvpv-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151426Z-vpvpv-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151437Z-vpv-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151447Z-vpv-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151458Z-vpvts-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151510Z-vpvts-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151522Z-vpvtv-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151533Z-vpvtv-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151545Z-vtv-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151557Z-vtv-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151607Z-vtvtv-gcc-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151618Z-vtvtv-llvm-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151633Z-vdotr-gcc-sum-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151644Z-vdotr-gcc-wrong-sum-m4` | DIFFERENT | holds, DIFFERENT |
| `20261229T151649Z-vdotr-llvm-sum-m4` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T151659Z-vdotr-llvm-wrong-sum-m4` | DIFFERENT | holds, DIFFERENT |

**`m4b`**, run by commit 470a692a2612, published in 4883d36d24bd. Checked again on 2026-12-30 by commit f0c6650ce392, with the rules 8a503105175d.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261230T020328Z-paper_example-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020356Z-strlen-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020412Z-aplas17-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020440Z-s000-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020451Z-s000-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020502Z-s1112-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020514Z-s1112-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020525Z-s112-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020539Z-s112-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020558Z-s121-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020611Z-s121-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020625Z-s1221-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020636Z-s1221-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020648Z-s122-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020703Z-s122-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020720Z-s1251-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020734Z-s1251-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020749Z-s127-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020802Z-s127-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020815Z-s1281-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020830Z-s1281-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020847Z-s1351-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020900Z-s1351-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020912Z-s162-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020925Z-s162-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020940Z-s173-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T020951Z-s173-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021003Z-s176-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021102Z-s176-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021129Z-s2244-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021142Z-s2244-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021157Z-s243-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021219Z-s243-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021235Z-s251-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021246Z-s251-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021257Z-s3251-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021317Z-s3251-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021341Z-s351-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021706Z-s351-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021717Z-s452-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021732Z-s452-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021754Z-s453-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021807Z-s453-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021826Z-sum1d-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021836Z-sum1d-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021846Z-vdotr-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021856Z-vdotr-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021906Z-vpvpv-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021917Z-vpvpv-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021928Z-vpv-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021939Z-vpv-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T021950Z-vpvts-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T022003Z-vpvts-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T022015Z-vpvtv-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T022026Z-vpvtv-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T022038Z-vtv-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T022049Z-vtv-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T022100Z-vtvtv-gcc-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T022111Z-vtvtv-llvm-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T022123Z-s000-gcc-wrong-lane-m4b` | DIFFERENT | holds, DIFFERENT |
| `20261230T022128Z-vdotr-gcc-sum-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T022138Z-vdotr-llvm-sum-m4b` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T022148Z-vdotr-gcc-wrong-sum-m4b` | DIFFERENT | holds, DIFFERENT |
| `20261230T022153Z-vdotr-llvm-wrong-sum-m4b` | DIFFERENT | holds, DIFFERENT |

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
and the *trial* ones tested the recording itself. [published.json](../parity/attempts/published.json) names every
launch of this table, and `parity/frozen.json` has its digest, so none of them can go missing or change without a word.

Of these launches, 76 name version 1 of the contracts. Today's is version 2. The two differ in what they say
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
| `20261229T084726Z-s452-gcc-main` | no answer in time, 60 min | 5,053 MiB |
| `20261229T094729Z-s452-llvm-main` | crashed close to its memory limit, 9 min | 11,143 MiB |
| `20261229T095607Z-s453-gcc-main` | no answer in time, 60 min | 8,586 MiB |
| `20261229T105614Z-s453-llvm-main` | crashed close to its memory limit, 13 min | 11,533 MiB |
| `20261229T110923Z-sum1d-gcc-main` | cut off |  |
| `20261229T111618Z-sum1d-gcc-main` | crashed close to its memory limit, 15 min | 11,534 MiB |
| `20261229T113139Z-sum1d-llvm-main` | crashed close to its memory limit, 12 min | 11,533 MiB |
| `20261229T114332Z-vdotr-gcc-main` | cut off |  |
| `20261229T123334Z-vdotr-gcc-main` | no answer in time, 60 min | 9,932 MiB |
| `20261229T133338Z-vdotr-llvm-main` | cut off |  |
| `20261229T142008Z-vdotr-llvm-main` | no answer in time, 60 min | 9,196 MiB |
| `20261229T152014Z-vpvpv-llvm-main` | crashed close to its memory limit, 22 min | 11,536 MiB |
| `20261229T154242Z-vpv-llvm-main` | crashed close to its memory limit, 16 min | 11,535 MiB |
| `20261229T155827Z-vpvts-gcc-main` | crashed close to its memory limit, 13 min | 11,173 MiB |
| `20261229T161122Z-vpvts-llvm-main` | crashed close to its memory limit, 48 min | 11,242 MiB |
| `20261229T165922Z-vpvtv-llvm-main` | crashed close to its memory limit, 21 min | 11,536 MiB |
| `20261229T172011Z-vtv-llvm-main` | no answer in time, 60 min | 9,199 MiB |
| `20261229T182018Z-vtvtv-llvm-main` | crashed close to its memory limit, 33 min | 11,062 MiB |
