# Benchmark

This is what the tool did with every case in `cases/`, run once each, one after the other. `make report` repeats it and rewrites this file.

- Date: 2026-12-28
- Machine: Intel(R) Xeon(R) Processor @ 2.10GHz, 4 cores, 16 GiB of memory, Linux
- Versions: python 3.13.18, bitwuzla 0.11.1, angr 10.0.10, pyvex 10.0.10, capstone 5.0.9
- Time for all cases: 148 s

## Verdicts

|  | x86-64 and x86-64 | x86-64 and AArch64 |
| --- | ---: | ---: |
| Pass: `EQUIVALENT`, with a complete proof | 8 | 7 |
| Fail: `DIFFERENT`, with an input that shows it | 6 | 6 |
| `UNKNOWN`, with a reason | 4 | 6 |
| Refused before any work, as the case file is wrong | 1 | 0 |
| **All cases** | 19 | 19 |
| Cases with the verdict that they should have | 19 | 19 |

What each case should give, and why, is written down in [`tests/matrix.toml`](../tests/matrix.toml).

## Case by case

*Test* is the row of the brief's test matrix that a case serves. *Time* is the whole command, about a second of which goes into loading angr. *SMT time* adds up the solver processes. Up to four run at once, so it can exceed the time. *Queries* counts every question to Bitwuzla, also those asked while searching for facts. *Proved* counts the obligations of the final attempt that hold, out of those it had. If a test run already settles the case, by a difference or a stray access, only the *entry* and *exits* questions have been asked, and they hold. *Predicates* counts the alignments tried. A run that ends earlier leaves a dash.

### x86-64 and x86-64

| Case | Test | Verdict | Time, s | SMT time, s | Queries | Verifier, MB | Solver, MB | Predicates | Nodes / edges | Proved |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `minimal` | T01 | EQUIVALENT | 1.5 | 0.1 | 12 | 154 | 22 | 1 | 2 / 1 | 11 / 11 |
| `mix-x86` | T01 | EQUIVALENT | 1.4 | 0.1 | 12 | 154 | 22 | 1 | 2 / 1 | 11 / 11 |
| `mix-one-bit` | T01 | DIFFERENT | 1.4 | 0.0 | 1 | 160 | 10 | 0 | – | 1 / 1 |
| `mix-one-bit-rare` | T01 | DIFFERENT | 1.4 | 0.1 | 13 | 158 | 22 | 1 | 2 / 1 | 10 / 11 |
| `step-x86` | T04 | EQUIVALENT | 1.9 | 1.1 | 19 | 154 | 24 | 1 | 2 / 1 | 18 / 18 |
| `step-low-half` | T04 | DIFFERENT | 1.3 | 0.0 | 1 | 160 | 16 | 0 | – | 1 / 1 |
| `overlap-x86` | T04 | EQUIVALENT | 1.9 | 1.5 | 24 | 154 | 26 | 1 | 2 / 1 | 20 / 20 |
| `guarded-store-x86` | T04 | EQUIVALENT | 1.9 | 1.5 | 42 | 154 | 26 | 1 | 2 / 2 | 36 / 36 |
| `poke-257-x86` | T05 | EQUIVALENT | 1.6 | 0.4 | 17 | 154 | 21 | 1 | 2 / 1 | 16 / 16 |
| `bitflip-x86` | T06 | EQUIVALENT | 12.5 | 20.5 | 194 | 162 | 34 | 1 | 3 / 6 | 100 / 100 |
| `dead-syscall` | T06 | EQUIVALENT | 12.3 | 20.5 | 198 | 162 | 34 | 1 | 3 / 6 | 103 / 103 |
| `wrong-mask` | T07 | DIFFERENT | 1.6 | 0.1 | 9 | 167 | 18 | 0 | – | 9 / 9 |
| `skip-odd` | T07 | DIFFERENT | 1.5 | 0.0 | 8 | 167 | 18 | 0 | – | 8 / 8 |
| `magic-value` | T07 | DIFFERENT | 10.6 | 17.6 | 228 | 170 | 28 | 1 | 3 / 6 | 99 / 100 |
| `even-only` | T08 | UNKNOWN: coverage | 11.1 | 22.3 | 210 | 164 | 30 | 201 | 3 / 4 | 65 / 66 |
| `rare-syscall` | T09 | UNKNOWN: unsupported | 14.0 | 20.4 | 202 | 396 | 34 | 1 | 3 / 6 | 103 / 104 |
| `past-the-end` | T09 | UNKNOWN: safety | 1.5 | 0.1 | 9 | 160 | 18 | 0 | – | 9 / 9 |
| `empty-contract` | T09 | UNKNOWN: contract | 1.4 | 0.1 | 9 | 154 | 18 | 0 | – | 5 / 9 |
| `invalid` | T09 | refused | 0.1 | – | – | – | – | – | – | – |

### x86-64 and AArch64

| Case | Test | Verdict | Time, s | SMT time, s | Queries | Verifier, MB | Solver, MB | Predicates | Nodes / edges | Proved |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `mix-cross` | T01 | EQUIVALENT | 1.4 | 0.1 | 9 | 156 | 22 | 1 | 2 / 1 | 8 / 8 |
| `mix-one-bit-cross` | T01 | DIFFERENT | 1.4 | 0.0 | 1 | 163 | 22 | 0 | – | 1 / 1 |
| `mix-one-bit-rare-cross` | T01 | DIFFERENT | 1.4 | 0.1 | 10 | 163 | 22 | 1 | 2 / 1 | 7 / 8 |
| `step-cross` | T04 | EQUIVALENT | 1.8 | 1.0 | 16 | 155 | 24 | 1 | 2 / 1 | 15 / 15 |
| `step-low-half-cross` | T04 | DIFFERENT | 1.4 | 0.0 | 1 | 162 | 12 | 0 | – | 1 / 1 |
| `overlap-cross` | T04 | EQUIVALENT | 1.8 | 1.4 | 21 | 156 | 26 | 1 | 2 / 1 | 17 / 17 |
| `guarded-store-cross` | T04 | EQUIVALENT | 1.8 | 1.4 | 36 | 156 | 26 | 1 | 2 / 2 | 30 / 30 |
| `poke-257-cross` | T05 | EQUIVALENT | 1.6 | 0.5 | 14 | 156 | 22 | 1 | 2 / 1 | 13 / 13 |
| `poke-256-bounded` | T05 | UNKNOWN: bounded | 3.5 | 1.6 | 7 | 195 | 64 | 0 | – | 7 / 7 |
| `poke-257-bounded` | T05 | UNKNOWN: addresses | 2.2 | 0.0 | 0 | 195 | – | 0 | – | 0 / 0 |
| `bitflip-cross` | T06 | EQUIVALENT | 5.3 | 8.5 | 107 | 164 | 28 | 1 | 3 / 6 | 76 / 76 |
| `dead-syscall-cross` | T06 | EQUIVALENT | 5.5 | 8.7 | 111 | 164 | 28 | 1 | 3 / 6 | 79 / 79 |
| `wrong-mask-cross` | T07 | DIFFERENT | 1.5 | 0.1 | 9 | 170 | 18 | 0 | – | 9 / 9 |
| `skip-odd-cross` | T07 | DIFFERENT | 1.6 | 0.1 | 8 | 170 | 18 | 0 | – | 8 / 8 |
| `magic-value-cross` | T07 | DIFFERENT | 5.3 | 7.8 | 121 | 172 | 24 | 1 | 3 / 6 | 75 / 76 |
| `even-only-cross` | T08 | UNKNOWN: coverage | 12.9 | 18.7 | 180 | 165 | 28 | 201 | 3 / 4 | 55 / 56 |
| `rare-syscall-cross` | T09 | UNKNOWN: unsupported | 7.0 | 8.6 | 115 | 397 | 28 | 1 | 3 / 6 | 79 / 80 |
| `past-the-end-cross` | T09 | UNKNOWN: safety | 1.5 | 0.1 | 9 | 162 | 16 | 0 | – | 9 / 9 |
| `too-little-time` | T09 | UNKNOWN: timeout | 8.1 | 7.6 | 235 | 173 | 28 | 139 | 3 / 6 | 65 / 76 |

## Obligations by type

| Type | What it shows | `bitflip-x86` | s | `bitflip-cross` | s | All of x86-64 and x86-64 | s | All of x86-64 and AArch64 | s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| entry | the contract can be met, and allows what it says it allows | 4 | 0.0 | 4 | 0.0 | 51 | 0.5 | 50 | 0.5 |
| exits | every way out of a block is known | 5 | 0.0 | 5 | 0.0 | 49 | 0.2 | 49 | 0.2 |
| safety | an access stays inside its region | 16 | 1.8 | 13 | 1.6 | 110 | 12.1 | 100 | 8.9 |
| coverage | a pair of paths without an edge is impossible | 8 | 0.3 | 8 | 0.1 | 45 | 1.4 | 53 | 0.4 |
| preservation | a fact still holds after an edge | 36 | 2.1 | 21 | 0.5 | 164 | 9.4 | 121 | 2.5 |
| frame | no byte outside the buffer changes | 8 | 6.0 | 8 | 3.6 | 44 | 31.7 | 52 | 20.4 |
| output | the caller sees the same, and gets its registers back | 21 | 0.8 | 15 | 0.6 | 160 | 6.0 | 125 | 4.0 |
| rank | a count falls, so the loop ends | 2 | 0.4 | 2 | 0.4 | 10 | 1.9 | 12 | 1.8 |

Each count is followed by the solver's time for it in seconds. *All of* means every case of a pairing, whatever its verdict.

## Where the time goes

| Seconds | `bitflip-x86` | `bitflip-cross` |
| --- | ---: | ---: |
| lifting | 0.07 | 0.07 |
| contract | 0.02 | 0.02 |
| concrete runs | 0.15 | 0.14 |
| alignment | 0.06 | 0.06 |
| learning | 0.05 | 0.03 |
| refinement | 6.95 | 1.31 |
| ranking | 0.52 | 0.41 |
| proof | 3.26 | 1.93 |

*Refinement* throws out the guessed facts that do not hold, and then the ones that follow from others. *Proof* asks every remaining obligation afresh.

## Four things that are easy to mix up

A function that lifts is not yet proved, and a proof is not a test. Each function is counted once per column here, even if several cases use it.

|  | x86-64 and x86-64 | x86-64 and AArch64 |
| --- | --- | --- |
| **Lifted**: functions in which every instruction is supported | 17 of 19 | 22 of 24 |
| **Executed exactly**: basic blocks turned into formulas | 62 of 64 | 64 of 66 |
| … loads and stores in them, each with its address kept as a formula | 64 | 62 |
| **Proved**: obligations that hold in the `EQUIVALENT` cases | 315 of 315 | 238 of 238 |
| **Tested**: inputs on which both functions ran | 1110 | 1174 |
| … basic blocks that some test run went through, without the bounded mode, which has no test runs | 62 of 64 | 61 of 63 |

## The memory checks of Appendix A

The brief comes with a query of its own. It asks whether two 4-byte inversions can ever differ from one 8-byte inversion at the same address. A second file has the wrong mask, so there the answer has to change. `make appendix` asks both again.

| File | Expected | Bitwuzla 0.11.1 says |
| --- | --- | --- |
| [`smt/memory-step.smt2`](../smt/memory-step.smt2) | unsat | unsat |
| [`smt/memory-step-mutant.smt2`](../smt/memory-step-mutant.smt2) | sat | sat |

## Approximations

There are none in a proof. An address is never replaced by a number: the lifter puts its own memory in the place of angr's, and a test fails if angr's concretization ever runs. An instruction that is not modelled exactly is refused.

The cases `poke-256-bounded` and `poke-257-bounded` are different. They use the bounded mode, which exists to debug the lifter. It fixes the buffer's address, lists every address that an access can have, and refuses more than 256. It never answers `EQUIVALENT`.

## What the lifter does not support

These functions contain an instruction that the lifter refuses. A refusal does not stop a proof. It adds one more place that the proof has to show to be out of reach.

| Case | Function | Not supported | What became of it |
| --- | --- | --- | --- |
| `dead-syscall` | `flip_pairs_dead_syscall`, x86-64 | `syscall at +0xb` | proved to be out of reach |
| `dead-syscall-cross` | `flip_pairs_dead_syscall`, AArch64 | `svc at +0x10` | proved to be out of reach |
| `rare-syscall` | `flip_pairs_syscall`, x86-64 | `syscall at +0x19` | unsupported behaviour in flip_pairs_syscall with B = 0, N = 40000: syscall at +0x19 |
| `rare-syscall-cross` | `flip_pairs_syscall`, AArch64 | `svc at +0x34` | unsupported behaviour in flip_pairs_syscall with B = 0, N = 40000: svc at +0x34 |

The instruction list was checked with small functions, at least one for every form of every accepted instruction. Each ran from 16 random states or more, once as lifted and once in the Unicorn emulator.

|  | x86-64 | AArch64 |
| --- | ---: | ---: |
| Instruction names that the lifter accepts | 93 | 119 |
| Sample functions made of them | 869 | 1296 |
| … that gave the same registers and memory in Unicorn | 869 | 1296 |
| Sample functions with something it must refuse | 294 | 31 |
| … that it refused, for the expected reason | 294 | 31 |

| ISA | Refused, by name |
| --- | --- |
| x86-64 | `16-bit-pop`, `16-bit-push`, `atomic-xchg`, `bsf`, `bt-with-variable-bit`, `bts`, `call`, `cmpxchg`, `cpuid`, `div`, `idiv`, `indirect-jump`, `int3`, `lea-with-prefix`, `load-from-fixed-address`, `lock-add`, `mov-with-prefix`, `mov-with-special-register`, `movups`, `popcnt`, `pushfq`, `rcl`, `rdtsc`, `rep-stosb`, `shld`, `std`, `store-to-fixed-address`, `stosb`, `syscall`, `ud2`, `undecodable`, `undefined-flag-CF`, `undefined-flag-OF`, `undefined-flag-PF`, `undefined-flag-SF`, `undefined-flag-ZF` |
| AArch64 | `bl`, `blr`, `br`, `brk`, `dmb`, `fmov`, `ldar`, `ldp-with-special-register`, `ldr-with-special-register`, `ldxr`, `load-from-fixed-address`, `mrs`, `msr`, `prfm`, `sdiv`, `stlr`, `store-to-fixed-address`, `stxr`, `svc`, `udiv`, `undecodable`, `undefined-flag-NZCV` |

These counts describe the samples and nothing more. They do not say what share of either instruction set the tool covers.
