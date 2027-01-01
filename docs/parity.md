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
| D, everything that the original supports | its tests have to pass on the release |
| E, wider coverage | its tests have to pass on the release |
| R, reliability and maintenance | its tests have to pass on the release |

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
| paper_example \* | proved | proved, 9 s | proved under the old contract | proved, 9 s | yes | yes |
| strlen \* | proved | proved, 5 min | cannot state it: reads anywhere | proved, 8 s | open: 27 | open: 2 |
| aplas17 \* | proved | proved, 8 min | cannot state it: fixed arrays | proved, 16 s | yes | yes |
| s000-gcc \* | proved | crashed close to its memory limit, 9 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| s000-llvm \* | proved | crashed close to its memory limit, 14 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| s1112-gcc \* | proved | crashed close to its memory limit, 14 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| s1112-llvm | proved | crashed close to its memory limit, 9 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| s112-gcc | proved | crashed close to its memory limit, 20 min | cannot state it: fixed arrays | proved, 8 s | yes | yes |
| s112-llvm | proved | crashed close to its memory limit, 4 min | cannot state it: fixed arrays | proved, 14 s | yes | yes |
| s121-gcc \* | proved | out of memory, 6 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| s121-llvm \* | proved | crashed close to its memory limit, 41 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| s1221-gcc \* | proved | crashed close to its memory limit, 8 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| s1221-llvm \* | proved | crashed close to its memory limit, 10 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| s122-gcc | proved | crashed close to its memory limit, 14 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| s122-llvm | proved | crashed close to its memory limit, 13 min | cannot state it: fixed arrays | proved, 14 s | open: 6 | yes |
| s1251-gcc \* | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 8 s | yes | yes |
| s1251-llvm | proved | out of memory, 15 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| s127-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| s127-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| s1281-gcc | proved | crashed close to its memory limit, 15 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| s1281-llvm | proved | crashed close to its memory limit, 18 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| s1351-gcc \* | proved | crashed close to its memory limit, 8 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| s1351-llvm \* | proved | crashed close to its memory limit, 34 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| s162-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| s162-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| s173-gcc \* | proved | crashed close to its memory limit, 8 min | cannot state it: fixed arrays | proved, 5 s | yes | yes |
| s173-llvm | proved | crashed close to its memory limit, 10 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| s176-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 28 s | yes | yes |
| s176-llvm | proved | out of memory, 10 min | cannot state it: fixed arrays | proved, 23 s | yes | yes |
| s2244-gcc \* | proved | crashed close to its memory limit, 10 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| s2244-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 8 s | yes | yes |
| s243-gcc | proved | crashed close to its memory limit, 5 min | cannot state it: fixed arrays | proved, 17 s | yes | yes |
| s243-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 11 s | yes | yes |
| s251-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| s251-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| s3251-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 12 s | yes | yes |
| s3251-llvm | proved | crashed close to its memory limit, 15 min | cannot state it: fixed arrays | proved, 20 s | yes | yes |
| s351-gcc | timed out | crashed, 28 min | cannot state it: fixed arrays | proved, 37 s | yes | yes |
| s351-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| s452-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 9 s | yes | yes |
| s452-llvm | proved | crashed close to its memory limit, 9 min | cannot state it: fixed arrays | proved, 16 s | yes | yes |
| s453-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| s453-llvm | proved | crashed close to its memory limit, 13 min | cannot state it: fixed arrays | proved, 15 s | yes | yes |
| sum1d-gcc | proved | crashed close to its memory limit, 15 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| sum1d-llvm | proved | crashed close to its memory limit, 12 min | cannot state it: fixed arrays | proved, 5 s | yes | yes |
| vdotr-gcc | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| vdotr-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 5 s | yes | yes |
| vpvpv-gcc \* | proved | out of memory, 9 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| vpvpv-llvm | proved | crashed close to its memory limit, 22 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| vpv-gcc \* | proved | crashed close to its memory limit, 6 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| vpv-llvm | proved | crashed close to its memory limit, 16 min | cannot state it: fixed arrays | proved, 5 s | yes | yes |
| vpvts-gcc | proved | crashed close to its memory limit, 13 min | cannot state it: fixed arrays | proved, 8 s | yes | yes |
| vpvts-llvm | proved | crashed close to its memory limit, 48 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| vpvtv-gcc \* | proved | crashed close to its memory limit, 7 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| vpvtv-llvm | proved | crashed close to its memory limit, 21 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| vtv-gcc \* | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| vtv-llvm | proved | no answer in time, 60 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |
| vtvtv-gcc \* | proved | crashed close to its memory limit, 6 min | cannot state it: fixed arrays | proved, 7 s | yes | yes |
| vtvtv-llvm | proved | crashed close to its memory limit, 33 min | cannot state it: fixed arrays | proved, 6 s | yes | yes |

\* one of the authors' 20 public comparisons.

## Beyond the 59

These 25 comparisons are not in the paper, so none of them counts as one of the 59. 25 of them have a run with the right answer.
[further.toml](../parity/further.toml) says what each one is for and which answer it needs. The tool sees neither. Where a function can read
outside its memory, `UNKNOWN` is right. Then the run has to give that as its reason, and the tool has to say it again to the judge.

| Comparison | For | It needs | Now |
| --- | --- | --- | --- |
| strlen-strict | 4.3-strlen, 6.3-strlen, N04 | `EQUIVALENT` | proved, 8 s |
| strlen-strict-one-short | N04 | `DIFFERENT` | different, 2 s |
| strlen-strict-skipped-zero | N04 | `DIFFERENT` | different, 2 s |
| strlen-strict-any-address | 4.3-strlen, N04 | `UNKNOWN` | unknown, as it should be, 2 s |
| strlen-strict-no-padding | 4.3-strlen, N04 | `UNKNOWN` | unknown, as it should be, 1 s |
| mix-words-lanes | E02 | `EQUIVALENT` | proved, 44 s |
| mix-words-lanes-wrong-arm | E02 | `DIFFERENT` | different, 2 s |
| dot-words-lanes | E02 | `EQUIVALENT` | proved, 32 s |
| dot-words-lanes-wrong-arm | E02 | `DIFFERENT` | different, 1 s |
| mix-lanes-lanes | E03 | `EQUIVALENT` | proved, 21 s |
| mix-lanes-lanes-wrong-x86 | E03 | `DIFFERENT` | different, 1 s |
| mix-lanes-lanes-wrong-arm | E03 | `DIFFERENT` | different, 2 s |
| dot-lanes-lanes | E03 | `EQUIVALENT` | proved, 12 s |
| dot-lanes-lanes-wrong-x86 | E03 | `DIFFERENT` | different, 1 s |
| dot-lanes-lanes-wrong-arm | E03 | `DIFFERENT` | different, 1 s |
| mix-words-lanes-again | E02, E04 | `EQUIVALENT` | proved, 24 s |
| mix-words-lanes-again-wrong-arm | E02, E04 | `DIFFERENT` | different, 2 s |
| dot-words-lanes-again | E02, E04 | `EQUIVALENT` | proved, 59 s |
| dot-words-lanes-again-wrong-arm | E02, E04 | `DIFFERENT` | different, 1 s |
| mix-lanes-lanes-again | E03, E04 | `EQUIVALENT` | proved, 18 s |
| mix-lanes-lanes-again-wrong-x86 | E03, E04 | `DIFFERENT` | different, 1 s |
| mix-lanes-lanes-again-wrong-arm | E03, E04 | `DIFFERENT` | different, 1 s |
| dot-lanes-lanes-again | E03, E04 | `EQUIVALENT` | proved, 30 s |
| dot-lanes-lanes-again-wrong-x86 | E03, E04 | `DIFFERENT` | different, 1 s |
| dot-lanes-lanes-again-wrong-arm | E03, E04 | `DIFFERENT` | different, 1 s |

## Every run of InvVexAlign

The series is `m5g`. Before its first run, a file in `parity/series` said what each run has to be: the comparison and its
contract, the two programs, the source of the tool, the solver, the limits and the whole command. `parity/judge.py` holds every run against that
file, and lets two new processes check the evidence, one without any installed package and one from the programs themselves.
It believes nothing that a run says about itself. This page was written from the packed files, and each of them was judged once more for it.
What earlier checks have found stands in `parity/validated`. It is only compared with that, and gives no run any credit.
`parity/history.py` knows every run that was started or published, so none of them can disappear from this list.

| Run | Answer | Obligations | Time | Counts |
| --- | --- | ---: | ---: | --- |
| `20261231T225503Z-paper_example-m5g` | EQUIVALENT | 113 | 9 s | yes |
| `20261231T225523Z-strlen-m5g` | EQUIVALENT | 288 | 8 s | yes |
| `20261231T225534Z-aplas17-m5g` | EQUIVALENT | 154 | 16 s | yes |
| `20261231T225553Z-s000-gcc-m5g` | EQUIVALENT | 91 | 7 s | yes |
| `20261231T225602Z-s000-llvm-m5g` | EQUIVALENT | 121 | 6 s | yes |
| `20261231T225612Z-s1112-gcc-m5g` | EQUIVALENT | 91 | 7 s | yes |
| `20261231T225622Z-s1112-llvm-m5g` | EQUIVALENT | 119 | 6 s | yes |
| `20261231T225631Z-s112-gcc-m5g` | EQUIVALENT | 132 | 8 s | yes |
| `20261231T225642Z-s112-llvm-m5g` | EQUIVALENT | 71 | 14 s | yes |
| `20261231T225658Z-s121-gcc-m5g` | EQUIVALENT | 126 | 7 s | yes |
| `20261231T225707Z-s121-llvm-m5g` | EQUIVALENT | 174 | 7 s | yes |
| `20261231T225717Z-s1221-gcc-m5g` | EQUIVALENT | 98 | 6 s | yes |
| `20261231T225726Z-s1221-llvm-m5g` | EQUIVALENT | 102 | 7 s | yes |
| `20261231T225736Z-s122-gcc-m5g` | EQUIVALENT | 163 | 9 s | yes |
| `20261231T225748Z-s122-llvm-m5g` | EQUIVALENT | 73 | 14 s | yes |
| `20261231T225804Z-s1251-gcc-m5g` | EQUIVALENT | 118 | 8 s | yes |
| `20261231T225814Z-s1251-llvm-m5g` | EQUIVALENT | 131 | 9 s | yes |
| `20261231T225828Z-s127-gcc-m5g` | EQUIVALENT | 242 | 6 s | yes |
| `20261231T225836Z-s127-llvm-m5g` | EQUIVALENT | 79 | 9 s | yes |
| `20261231T225848Z-s1281-gcc-m5g` | EQUIVALENT | 126 | 9 s | yes |
| `20261231T225859Z-s1281-llvm-m5g` | EQUIVALENT | 139 | 9 s | yes |
| `20261231T225912Z-s1351-gcc-m5g` | EQUIVALENT | 89 | 7 s | yes |
| `20261231T225921Z-s1351-llvm-m5g` | EQUIVALENT | 129 | 6 s | yes |
| `20261231T225931Z-s162-gcc-m5g` | EQUIVALENT | 138 | 7 s | yes |
| `20261231T225940Z-s162-llvm-m5g` | EQUIVALENT | 188 | 7 s | yes |
| `20261231T225950Z-s173-gcc-m5g` | EQUIVALENT | 150 | 5 s | yes |
| `20261231T225958Z-s173-llvm-m5g` | EQUIVALENT | 128 | 6 s | yes |
| `20261231T230007Z-s176-gcc-m5g` | EQUIVALENT | 706 | 28 s | yes |
| `20261231T230043Z-s176-llvm-m5g` | EQUIVALENT | 118 | 23 s | yes |
| `20261231T230108Z-s2244-gcc-m5g` | EQUIVALENT | 161 | 7 s | yes |
| `20261231T230117Z-s2244-llvm-m5g` | EQUIVALENT | 216 | 8 s | yes |
| `20261231T230128Z-s243-gcc-m5g` | EQUIVALENT | 81 | 17 s | yes |
| `20261231T230148Z-s243-llvm-m5g` | EQUIVALENT | 187 | 11 s | yes |
| `20261231T230203Z-s251-gcc-m5g` | EQUIVALENT | 95 | 7 s | yes |
| `20261231T230213Z-s251-llvm-m5g` | EQUIVALENT | 137 | 6 s | yes |
| `20261231T230224Z-s3251-gcc-m5g` | EQUIVALENT | 217 | 12 s | yes |
| `20261231T230242Z-s3251-llvm-m5g` | EQUIVALENT | 85 | 20 s | yes |
| `20261231T230304Z-s351-gcc-m5g` | EQUIVALENT | 1376 | 37 s | yes |
| `20261231T230354Z-s351-llvm-m5g` | EQUIVALENT | 107 | 6 s | yes |
| `20261231T230402Z-s452-gcc-m5g` | EQUIVALENT | 113 | 9 s | yes |
| `20261231T230414Z-s452-llvm-m5g` | EQUIVALENT | 67 | 16 s | yes |
| `20261231T230432Z-s453-gcc-m5g` | EQUIVALENT | 109 | 7 s | yes |
| `20261231T230441Z-s453-llvm-m5g` | EQUIVALENT | 71 | 15 s | yes |
| `20261231T230459Z-sum1d-gcc-m5g` | EQUIVALENT | 62 | 6 s | yes |
| `20261231T230507Z-sum1d-llvm-m5g` | EQUIVALENT | 83 | 5 s | yes |
| `20261231T230513Z-vdotr-gcc-m5g` | EQUIVALENT | 66 | 6 s | yes |
| `20261231T230521Z-vdotr-llvm-m5g` | EQUIVALENT | 91 | 5 s | yes |
| `20261231T230528Z-vpvpv-gcc-m5g` | EQUIVALENT | 95 | 7 s | yes |
| `20261231T230537Z-vpvpv-llvm-m5g` | EQUIVALENT | 137 | 6 s | yes |
| `20261231T230546Z-vpv-gcc-m5g` | EQUIVALENT | 89 | 6 s | yes |
| `20261231T230555Z-vpv-llvm-m5g` | EQUIVALENT | 125 | 5 s | yes |
| `20261231T230604Z-vpvts-gcc-m5g` | EQUIVALENT | 105 | 8 s | yes |
| `20261231T230615Z-vpvts-llvm-m5g` | EQUIVALENT | 133 | 6 s | yes |
| `20261231T230624Z-vpvtv-gcc-m5g` | EQUIVALENT | 95 | 7 s | yes |
| `20261231T230633Z-vpvtv-llvm-m5g` | EQUIVALENT | 137 | 6 s | yes |
| `20261231T230643Z-vtv-gcc-m5g` | EQUIVALENT | 89 | 6 s | yes |
| `20261231T230652Z-vtv-llvm-m5g` | EQUIVALENT | 125 | 6 s | yes |
| `20261231T230701Z-vtvtv-gcc-m5g` | EQUIVALENT | 95 | 7 s | yes |
| `20261231T230710Z-vtvtv-llvm-m5g` | EQUIVALENT | 137 | 6 s | yes |
| `20261231T230720Z-s000-gcc-wrong-lane-m5g` | DIFFERENT | 7 | 2 s | yes |
| `20261231T230723Z-vdotr-gcc-sum-m5g` | EQUIVALENT | 72 | 5 s | yes |
| `20261231T230730Z-vdotr-llvm-sum-m5g` | EQUIVALENT | 97 | 4 s | yes |
| `20261231T230736Z-vdotr-gcc-wrong-sum-m5g` | DIFFERENT | 7 | 2 s | yes |
| `20261231T230740Z-vdotr-llvm-wrong-sum-m5g` | DIFFERENT | 10 | 2 s | yes |
| `20261231T230743Z-strlen-strict-m5g` | EQUIVALENT | 278 | 8 s | yes |
| `20261231T230757Z-strlen-strict-one-short-m5g` | DIFFERENT | 19 | 2 s | yes |
| `20261231T230801Z-strlen-strict-skipped-zero-m5g` | DIFFERENT | 19 | 2 s | yes |
| `20261231T230804Z-strlen-strict-any-address-m5g` | UNKNOWN | 19 | 2 s | yes |
| `20261231T230810Z-strlen-strict-no-padding-m5g` | UNKNOWN | 19 | 1 s | yes |
| `20261231T230814Z-mix-words-lanes-m5g` | EQUIVALENT | 132 | 44 s | yes |
| `20261231T230948Z-mix-words-lanes-wrong-arm-m5g` | DIFFERENT | 12 | 2 s | yes |
| `20261231T230951Z-dot-words-lanes-m5g` | EQUIVALENT | 112 | 32 s | yes |
| `20261231T231033Z-dot-words-lanes-wrong-arm-m5g` | DIFFERENT | 10 | 1 s | yes |
| `20261231T231035Z-mix-lanes-lanes-m5g` | EQUIVALENT | 140 | 21 s | yes |
| `20261231T231121Z-mix-lanes-lanes-wrong-x86-m5g` | DIFFERENT | 15 | 1 s | yes |
| `20261231T231124Z-mix-lanes-lanes-wrong-arm-m5g` | DIFFERENT | 15 | 2 s | yes |
| `20261231T231127Z-dot-lanes-lanes-m5g` | EQUIVALENT | 112 | 12 s | yes |
| `20261231T231146Z-dot-lanes-lanes-wrong-x86-m5g` | DIFFERENT | 12 | 1 s | yes |
| `20261231T231149Z-dot-lanes-lanes-wrong-arm-m5g` | DIFFERENT | 12 | 1 s | yes |
| `20261231T231152Z-mix-words-lanes-again-m5g` | EQUIVALENT | 88 | 24 s | yes |
| `20261231T231238Z-mix-words-lanes-again-wrong-arm-m5g` | DIFFERENT | 8 | 2 s | yes |
| `20261231T231241Z-dot-words-lanes-again-m5g` | EQUIVALENT | 78 | 59 s | yes |
| `20261231T231401Z-dot-words-lanes-again-wrong-arm-m5g` | DIFFERENT | 7 | 1 s | yes |
| `20261231T231404Z-mix-lanes-lanes-again-m5g` | EQUIVALENT | 95 | 18 s | yes |
| `20261231T231431Z-mix-lanes-lanes-again-wrong-x86-m5g` | DIFFERENT | 9 | 1 s | yes |
| `20261231T231434Z-mix-lanes-lanes-again-wrong-arm-m5g` | DIFFERENT | 9 | 1 s | yes |
| `20261231T231437Z-dot-lanes-lanes-again-m5g` | EQUIVALENT | 78 | 30 s | yes |
| `20261231T231520Z-dot-lanes-lanes-again-wrong-x86-m5g` | DIFFERENT | 8 | 1 s | yes |
| `20261231T231523Z-dot-lanes-lanes-again-wrong-arm-m5g` | DIFFERENT | 8 | 1 s | yes |

Proofs that count: `paper_example`, `strlen`, `aplas17`, `s000-gcc`, `s000-llvm`, `s1112-gcc`, `s1112-llvm`, `s112-gcc`, `s112-llvm`, `s121-gcc`, `s121-llvm`, `s1221-gcc`, `s1221-llvm`, `s122-gcc`, `s122-llvm`, `s1251-gcc`, `s1251-llvm`, `s127-gcc`, `s127-llvm`, `s1281-gcc`, `s1281-llvm`, `s1351-gcc`, `s1351-llvm`, `s162-gcc`, `s162-llvm`, `s173-gcc`, `s173-llvm`, `s176-gcc`, `s176-llvm`, `s2244-gcc`, `s2244-llvm`, `s243-gcc`, `s243-llvm`, `s251-gcc`, `s251-llvm`, `s3251-gcc`, `s3251-llvm`, `s351-gcc`, `s351-llvm`, `s452-gcc`, `s452-llvm`, `s453-gcc`, `s453-llvm`, `sum1d-gcc`, `sum1d-llvm`, `vdotr-gcc`, `vdotr-llvm`, `vpvpv-gcc`, `vpvpv-llvm`, `vpv-gcc`, `vpv-llvm`, `vpvts-gcc`, `vpvts-llvm`, `vpvtv-gcc`, `vpvtv-llvm`, `vtv-gcc`, `vtv-llvm`, `vtvtv-gcc`, `vtvtv-llvm`, `vdotr-gcc-sum`, `vdotr-llvm-sum`, `strlen-strict`, `mix-words-lanes`, `dot-words-lanes`, `mix-lanes-lanes`, `dot-lanes-lanes`, `mix-words-lanes-again`, `dot-words-lanes-again`, `mix-lanes-lanes-again`, `dot-lanes-lanes-again`.
Mistakes that were found and confirmed on both programs: `s000-gcc-wrong-lane`, `vdotr-gcc-wrong-sum`, `vdotr-llvm-wrong-sum`, `strlen-strict-one-short`, `strlen-strict-skipped-zero`, `mix-words-lanes-wrong-arm`, `dot-words-lanes-wrong-arm`, `mix-lanes-lanes-wrong-x86`, `mix-lanes-lanes-wrong-arm`, `dot-lanes-lanes-wrong-x86`, `dot-lanes-lanes-wrong-arm`, `mix-words-lanes-again-wrong-arm`, `dot-words-lanes-again-wrong-arm`, `mix-lanes-lanes-again-wrong-x86`, `mix-lanes-lanes-again-wrong-arm`, `dot-lanes-lanes-again-wrong-x86`, `dot-lanes-lanes-again-wrong-arm`.

## Runs of earlier versions

These runs belong to earlier series. Since then the tool or its plan has changed. They stay as they were, and none counts in the tables above. *It
said* is only what the run itself put on record on that day. *Today's check* comes from the recorded check under today's rules (re-verified from the
packed files with `--recheck-archive` or `make parity-recheck`).

**`m3`**, run by commit d9bf3bb2a977, published in 61b8c05b7389. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261229T105418Z-s000-gcc-wrong-lane-m3` | DIFFERENT | holds, DIFFERENT |
| `20261229T105428Z-s000-gcc-m3` | EQUIVALENT | holds, EQUIVALENT |

**`m3b`**, run by commit e786493ff5f2, published in 61b8c05b7389. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261229T123341Z-s000-gcc-wrong-lane-m3b` | DIFFERENT | holds, DIFFERENT |
| `20261229T123357Z-s000-gcc-m3b` | EQUIVALENT | holds, EQUIVALENT |

**`m3c`**, run by commit f67422f6f1df, published in 28a84674bb5d. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261229T211708Z-s000-gcc-m3c` | EQUIVALENT | holds, EQUIVALENT |
| `20261229T211723Z-s000-gcc-wrong-lane-m3c` | DIFFERENT | holds, DIFFERENT |

**`m3d`**, run by commit d4869922e802, published in ba62ca39fafe. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261230T081658Z-s000-gcc-m3d` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T081710Z-s000-gcc-wrong-lane-m3d` | DIFFERENT | holds, DIFFERENT |

**`m3e`**, run by commit 2acc7b68ef07, published in 1f829e62d562. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261230T102224Z-s000-gcc-m3e` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T102242Z-s000-gcc-wrong-lane-m3e` | DIFFERENT | holds, DIFFERENT |

**`m4`**, run by commit 80d92fc96523, published in 68883db19e65. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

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

**`m4b`**, run by commit 470a692a2612, published in 4883d36d24bd. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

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

**`m4c`**, run by commit 1e2a22915f98, published in 8d4584b5c5c1. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261230T124903Z-paper_example-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T124934Z-strlen-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T124949Z-aplas17-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125017Z-s000-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125032Z-s000-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125043Z-s1112-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125055Z-s1112-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125108Z-s112-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125123Z-s112-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125142Z-s121-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125156Z-s121-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125212Z-s1221-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125227Z-s1221-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125240Z-s122-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125258Z-s122-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125318Z-s1251-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125334Z-s1251-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125353Z-s127-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125407Z-s127-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125423Z-s1281-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125438Z-s1281-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125455Z-s1351-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125507Z-s1351-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125521Z-s162-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125534Z-s162-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125550Z-s173-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125601Z-s173-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125615Z-s176-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125718Z-s176-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125749Z-s2244-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125804Z-s2244-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125820Z-s243-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125845Z-s243-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125904Z-s251-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125916Z-s251-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125929Z-s3251-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T125952Z-s3251-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130019Z-s351-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130408Z-s351-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130418Z-s452-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130435Z-s452-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130458Z-s453-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130515Z-s453-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130538Z-sum1d-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130550Z-sum1d-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130602Z-vdotr-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130613Z-vdotr-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130624Z-vpvpv-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130637Z-vpvpv-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130650Z-vpv-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130703Z-vpv-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130716Z-vpvts-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130730Z-vpvts-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130743Z-vpvtv-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130756Z-vpvtv-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130809Z-vtv-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130822Z-vtv-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130834Z-vtvtv-gcc-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130846Z-vtvtv-llvm-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130900Z-s000-gcc-wrong-lane-m4c` | DIFFERENT | holds, DIFFERENT |
| `20261230T130909Z-vdotr-gcc-sum-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130926Z-vdotr-llvm-sum-m4c` | EQUIVALENT | holds, EQUIVALENT |
| `20261230T130938Z-vdotr-gcc-wrong-sum-m4c` | DIFFERENT | holds, DIFFERENT |
| `20261230T130944Z-vdotr-llvm-wrong-sum-m4c` | DIFFERENT | holds, DIFFERENT |

**`m5b`**, run by commit c3bacbade57f, published in d5317627978c. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261231T045835Z-paper_example-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T045900Z-strlen-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T045917Z-aplas17-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T045949Z-s000-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050003Z-s000-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050016Z-s1112-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050031Z-s1112-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050045Z-s112-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050101Z-s112-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050127Z-s121-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050141Z-s121-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050157Z-s1221-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050211Z-s1221-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050225Z-s122-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050243Z-s122-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050309Z-s1251-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050326Z-s1251-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050344Z-s127-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050357Z-s127-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050415Z-s1281-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050433Z-s1281-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050452Z-s1351-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050506Z-s1351-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050519Z-s162-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050534Z-s162-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050550Z-s173-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050602Z-s173-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050615Z-s176-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050720Z-s176-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050802Z-s2244-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050818Z-s2244-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050836Z-s243-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050908Z-s243-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050928Z-s251-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050942Z-s251-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T050955Z-s3251-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051020Z-s3251-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051054Z-s351-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051204Z-s351-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051218Z-s452-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051235Z-s452-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051303Z-s453-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051317Z-s453-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051345Z-sum1d-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051356Z-sum1d-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051407Z-vdotr-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051420Z-vdotr-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051430Z-vpvpv-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051444Z-vpvpv-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051457Z-vpv-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051510Z-vpv-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051523Z-vpvts-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051540Z-vpvts-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051553Z-vpvtv-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051607Z-vpvtv-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051620Z-vtv-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051634Z-vtv-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051646Z-vtvtv-gcc-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051700Z-vtvtv-llvm-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051713Z-s000-gcc-wrong-lane-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T051719Z-vdotr-gcc-sum-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051731Z-vdotr-llvm-sum-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051742Z-vdotr-gcc-wrong-sum-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T051748Z-vdotr-llvm-wrong-sum-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T051753Z-strlen-strict-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T051817Z-strlen-strict-one-short-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T051822Z-strlen-strict-skipped-zero-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T051828Z-strlen-strict-any-address-m5b` | UNKNOWN | holds, UNKNOWN |
| `20261231T051837Z-strlen-strict-no-padding-m5b` | UNKNOWN | holds, UNKNOWN |
| `20261231T051843Z-mix-words-lanes-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T052049Z-mix-words-lanes-wrong-arm-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T052053Z-dot-words-lanes-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T052143Z-dot-words-lanes-wrong-arm-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T052147Z-mix-lanes-lanes-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T052249Z-mix-lanes-lanes-wrong-x86-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T052254Z-mix-lanes-lanes-wrong-arm-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T052258Z-dot-lanes-lanes-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T052324Z-dot-lanes-lanes-wrong-x86-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T052328Z-dot-lanes-lanes-wrong-arm-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T052333Z-mix-words-lanes-again-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T052434Z-mix-words-lanes-again-wrong-arm-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T052440Z-dot-words-lanes-again-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T052619Z-dot-words-lanes-again-wrong-arm-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T052623Z-mix-lanes-lanes-again-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T052703Z-mix-lanes-lanes-again-wrong-x86-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T052707Z-mix-lanes-lanes-again-wrong-arm-m5b` | DIFFERENT | holds, DIFFERENT |
| `20261231T052711Z-dot-lanes-lanes-again-m5b` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T052806Z-dot-lanes-lanes-again-wrong-x86-m5b` | UNKNOWN | holds, UNKNOWN |
| `20261231T052812Z-dot-lanes-lanes-again-wrong-x86-m5b` | UNKNOWN | holds, UNKNOWN |
| `20261231T052817Z-dot-lanes-lanes-again-wrong-arm-m5b` | UNKNOWN | holds, UNKNOWN |
| `20261231T052823Z-dot-lanes-lanes-again-wrong-arm-m5b` | UNKNOWN | holds, UNKNOWN |

**`m5c`**, run by commit eafb314d4f5e, published in 6a6d9f1760a7. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261231T054840Z-paper_example-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T054907Z-strlen-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T054926Z-aplas17-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T054957Z-s000-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055011Z-s000-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055024Z-s1112-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055038Z-s1112-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055052Z-s112-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055110Z-s112-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055137Z-s121-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055153Z-s121-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055211Z-s1221-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055226Z-s1221-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055241Z-s122-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055303Z-s122-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055330Z-s1251-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055348Z-s1251-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055411Z-s127-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055429Z-s127-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055449Z-s1281-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055508Z-s1281-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055535Z-s1351-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055551Z-s1351-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055606Z-s162-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055623Z-s162-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055641Z-s173-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055655Z-s173-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055710Z-s176-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055824Z-s176-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055910Z-s2244-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055927Z-s2244-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T055946Z-s243-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060023Z-s243-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060047Z-s251-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060102Z-s251-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060116Z-s3251-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060142Z-s3251-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060218Z-s351-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060339Z-s351-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060353Z-s452-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060409Z-s452-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060438Z-s453-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060453Z-s453-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060520Z-sum1d-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060532Z-sum1d-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060542Z-vdotr-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060555Z-vdotr-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060606Z-vpvpv-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060620Z-vpvpv-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060633Z-vpv-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060647Z-vpv-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060700Z-vpvts-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060717Z-vpvts-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060730Z-vpvtv-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060745Z-vpvtv-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060759Z-vtv-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060813Z-vtv-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060827Z-vtvtv-gcc-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060841Z-vtvtv-llvm-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060855Z-s000-gcc-wrong-lane-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T060902Z-vdotr-gcc-sum-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060916Z-vdotr-llvm-sum-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T060928Z-vdotr-gcc-wrong-sum-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T060934Z-vdotr-llvm-wrong-sum-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T060940Z-strlen-strict-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T061006Z-strlen-strict-one-short-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061012Z-strlen-strict-skipped-zero-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061018Z-strlen-strict-any-address-m5c` | UNKNOWN | holds, UNKNOWN |
| `20261231T061026Z-strlen-strict-no-padding-m5c` | UNKNOWN | holds, UNKNOWN |
| `20261231T061032Z-mix-words-lanes-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T061237Z-mix-words-lanes-wrong-arm-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061242Z-dot-words-lanes-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T061332Z-dot-words-lanes-wrong-arm-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061337Z-mix-lanes-lanes-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T061439Z-mix-lanes-lanes-wrong-x86-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061444Z-mix-lanes-lanes-wrong-arm-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061448Z-dot-lanes-lanes-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T061513Z-dot-lanes-lanes-wrong-x86-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061517Z-dot-lanes-lanes-wrong-arm-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061522Z-mix-words-lanes-again-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T061620Z-mix-words-lanes-again-wrong-arm-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061625Z-dot-words-lanes-again-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T061801Z-dot-words-lanes-again-wrong-arm-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061805Z-mix-lanes-lanes-again-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T061840Z-mix-lanes-lanes-again-wrong-x86-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061844Z-mix-lanes-lanes-again-wrong-arm-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061848Z-dot-lanes-lanes-again-m5c` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T061942Z-dot-lanes-lanes-again-wrong-x86-m5c` | DIFFERENT | holds, DIFFERENT |
| `20261231T061947Z-dot-lanes-lanes-again-wrong-arm-m5c` | DIFFERENT | holds, DIFFERENT |

**`m5d`**, run by commit e1b40e37b7f9, published in fddcb4531b52. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261231T072846Z-paper_example-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T072910Z-strlen-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T072926Z-aplas17-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T072957Z-s000-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073012Z-s000-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073027Z-s1112-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073042Z-s1112-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073058Z-s112-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073115Z-s112-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073141Z-s121-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073155Z-s121-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073211Z-s1221-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073225Z-s1221-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073242Z-s122-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073305Z-s122-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073331Z-s1251-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073347Z-s1251-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073411Z-s127-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073425Z-s127-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073444Z-s1281-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073502Z-s1281-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073526Z-s1351-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073540Z-s1351-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073559Z-s162-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073614Z-s162-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073631Z-s173-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073644Z-s173-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073701Z-s176-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073815Z-s176-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073900Z-s2244-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073917Z-s2244-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T073937Z-s243-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074009Z-s243-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074031Z-s251-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074045Z-s251-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074102Z-s3251-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074132Z-s3251-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074208Z-s351-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074323Z-s351-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074337Z-s452-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074355Z-s452-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074424Z-s453-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074440Z-s453-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074507Z-sum1d-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074519Z-sum1d-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074530Z-vdotr-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074542Z-vdotr-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074553Z-vpvpv-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074608Z-vpvpv-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074626Z-vpv-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074640Z-vpv-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074657Z-vpvts-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074714Z-vpvts-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074732Z-vpvtv-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074748Z-vpvtv-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074808Z-vtv-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074824Z-vtv-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074843Z-vtvtv-gcc-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074900Z-vtvtv-llvm-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074920Z-s000-gcc-wrong-lane-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T074926Z-vdotr-gcc-sum-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074940Z-vdotr-llvm-sum-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T074953Z-vdotr-gcc-wrong-sum-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T074959Z-vdotr-llvm-wrong-sum-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075005Z-strlen-strict-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T075032Z-strlen-strict-one-short-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075038Z-strlen-strict-skipped-zero-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075044Z-strlen-strict-any-address-m5d` | UNKNOWN | holds, UNKNOWN |
| `20261231T075053Z-strlen-strict-no-padding-m5d` | UNKNOWN | holds, UNKNOWN |
| `20261231T075101Z-mix-words-lanes-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T075313Z-mix-words-lanes-wrong-arm-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075318Z-dot-words-lanes-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T075408Z-dot-words-lanes-wrong-arm-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075412Z-mix-lanes-lanes-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T075514Z-mix-lanes-lanes-wrong-x86-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075519Z-mix-lanes-lanes-wrong-arm-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075523Z-dot-lanes-lanes-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T075549Z-dot-lanes-lanes-wrong-x86-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075553Z-dot-lanes-lanes-wrong-arm-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075558Z-mix-words-lanes-again-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T075657Z-mix-words-lanes-again-wrong-arm-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075702Z-dot-words-lanes-again-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T075840Z-dot-words-lanes-again-wrong-arm-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075845Z-mix-lanes-lanes-again-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T075922Z-mix-lanes-lanes-again-wrong-x86-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075926Z-mix-lanes-lanes-again-wrong-arm-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T075930Z-dot-lanes-lanes-again-m5d` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T080026Z-dot-lanes-lanes-again-wrong-x86-m5d` | DIFFERENT | holds, DIFFERENT |
| `20261231T080031Z-dot-lanes-lanes-again-wrong-arm-m5d` | DIFFERENT | holds, DIFFERENT |

**`m5e`**, run by commit b9d7703741bf, published in 3ef924164f34. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261231T083352Z-paper_example-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083420Z-strlen-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083440Z-aplas17-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083511Z-s000-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083527Z-s000-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083544Z-s1112-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083601Z-s1112-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083623Z-s112-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083642Z-s112-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083711Z-s121-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083728Z-s121-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083746Z-s1221-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083802Z-s1221-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083821Z-s122-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083848Z-s122-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083919Z-s1251-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T083941Z-s1251-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084007Z-s127-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084024Z-s127-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084045Z-s1281-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084107Z-s1281-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084136Z-s1351-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084152Z-s1351-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084211Z-s162-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084228Z-s162-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084247Z-s173-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084301Z-s173-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084319Z-s176-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084439Z-s176-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084525Z-s2244-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084544Z-s2244-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084605Z-s243-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084642Z-s243-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084706Z-s251-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084722Z-s251-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084741Z-s3251-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084814Z-s3251-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T084856Z-s351-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085021Z-s351-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085037Z-s452-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085056Z-s452-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085126Z-s453-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085142Z-s453-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085211Z-sum1d-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085223Z-sum1d-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085235Z-vdotr-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085248Z-vdotr-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085300Z-vpvpv-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085315Z-vpvpv-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085332Z-vpv-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085347Z-vpv-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085403Z-vpvts-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085420Z-vpvts-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085438Z-vpvtv-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085453Z-vpvtv-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085511Z-vtv-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085525Z-vtv-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085542Z-vtvtv-gcc-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085557Z-vtvtv-llvm-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085615Z-s000-gcc-wrong-lane-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T085622Z-vdotr-gcc-sum-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085636Z-vdotr-llvm-sum-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085648Z-vdotr-gcc-wrong-sum-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T085654Z-vdotr-llvm-wrong-sum-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T085701Z-strlen-strict-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T085728Z-strlen-strict-one-short-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T085736Z-strlen-strict-skipped-zero-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T085743Z-strlen-strict-any-address-m5e` | UNKNOWN | holds, UNKNOWN |
| `20261231T085752Z-strlen-strict-no-padding-m5e` | UNKNOWN | holds, UNKNOWN |
| `20261231T085759Z-mix-words-lanes-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T090009Z-mix-words-lanes-wrong-arm-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T090014Z-dot-words-lanes-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T090106Z-dot-words-lanes-wrong-arm-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T090111Z-mix-lanes-lanes-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T090213Z-mix-lanes-lanes-wrong-x86-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T090218Z-mix-lanes-lanes-wrong-arm-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T090223Z-dot-lanes-lanes-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T090250Z-dot-lanes-lanes-wrong-x86-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T090255Z-dot-lanes-lanes-wrong-arm-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T090300Z-mix-words-lanes-again-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T090403Z-mix-words-lanes-again-wrong-arm-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T090407Z-dot-words-lanes-again-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T090553Z-dot-words-lanes-again-wrong-arm-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T090558Z-mix-lanes-lanes-again-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T090640Z-mix-lanes-lanes-again-wrong-x86-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T090646Z-mix-lanes-lanes-again-wrong-arm-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T090650Z-dot-lanes-lanes-again-m5e` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T090748Z-dot-lanes-lanes-again-wrong-x86-m5e` | DIFFERENT | holds, DIFFERENT |
| `20261231T090752Z-dot-lanes-lanes-again-wrong-arm-m5e` | DIFFERENT | holds, DIFFERENT |

**`m5f`**, run by commit 45d6e9764721, published in b32b554f7c81. Checked again on 2026-12-31 by commit ef4a3e41fe3c, with the rules a2d43acdfcdb.

| Run | It said | Today's check |
| --- | --- | --- |
| `20261231T202815Z-aplas17-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-paper_example-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s000-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s000-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s1112-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s1112-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s112-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s112-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s121-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s121-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s122-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s122-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s1221-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s1221-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s1251-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s1251-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s127-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s127-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s1281-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s1281-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s1351-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s1351-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s162-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s162-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s173-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s173-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s176-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s176-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s2244-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s2244-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-s243-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202815Z-strlen-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202823Z-s243-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202824Z-s251-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202824Z-s251-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202824Z-s3251-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202824Z-s3251-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202824Z-s351-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202824Z-s351-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202824Z-s452-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202824Z-s452-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202825Z-s453-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202825Z-s453-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202825Z-sum1d-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202825Z-sum1d-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202825Z-vdotr-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202825Z-vdotr-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202825Z-vpvpv-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202826Z-vpv-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202826Z-vpv-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202826Z-vpvpv-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202826Z-vpvts-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202827Z-vpvts-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202828Z-vpvtv-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202829Z-vpvtv-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202829Z-vtv-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202831Z-vtv-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202831Z-vtvtv-gcc-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202832Z-vtvtv-llvm-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202833Z-mix-words-lanes-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202833Z-mix-words-lanes-wrong-arm-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202833Z-strlen-strict-any-address-m5f` | UNKNOWN | holds, UNKNOWN |
| `20261231T202833Z-strlen-strict-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202833Z-strlen-strict-no-padding-m5f` | UNKNOWN | holds, UNKNOWN |
| `20261231T202833Z-strlen-strict-one-short-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202833Z-strlen-strict-skipped-zero-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202834Z-dot-words-lanes-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202834Z-dot-words-lanes-wrong-arm-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202834Z-mix-lanes-lanes-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202834Z-mix-lanes-lanes-wrong-x86-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202835Z-dot-lanes-lanes-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202835Z-dot-lanes-lanes-wrong-arm-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202835Z-dot-lanes-lanes-wrong-x86-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202835Z-mix-lanes-lanes-wrong-arm-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202835Z-mix-words-lanes-again-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202836Z-mix-words-lanes-again-wrong-arm-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202837Z-dot-lanes-lanes-again-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202837Z-dot-words-lanes-again-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202837Z-dot-words-lanes-again-wrong-arm-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202837Z-mix-lanes-lanes-again-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T202837Z-mix-lanes-lanes-again-wrong-arm-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202837Z-mix-lanes-lanes-again-wrong-x86-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202838Z-dot-lanes-lanes-again-wrong-arm-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T202838Z-dot-lanes-lanes-again-wrong-x86-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T203019Z-s000-gcc-wrong-lane-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T203019Z-vdotr-gcc-sum-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T203019Z-vdotr-gcc-wrong-sum-m5f` | DIFFERENT | holds, DIFFERENT |
| `20261231T203019Z-vdotr-llvm-sum-m5f` | EQUIVALENT | holds, EQUIVALENT |
| `20261231T203019Z-vdotr-llvm-wrong-sum-m5f` | DIFFERENT | holds, DIFFERENT |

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
