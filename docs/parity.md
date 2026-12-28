# Parity with the PLDI 2019 checker

This page is written by `parity/report.py` from recorded runs. Do not edit it.

InvVexAlign proves 0 of the 59 comparisons. Before this work it proved 1.

| Gate | State | What is missing |
| --- | --- | --- |
| B, the authors' 20 public comparisons | open | 20 required proofs |
| C, all of the paper's comparisons | open | 58 required proofs |

## Every comparison

The first column of outcomes is the paper's. The second is the authors' own checker, run here on one core for up to an hour.
The third says what stopped InvVexAlign before this work: the first instruction it refused in each function, and what its
contracts could not say. *Fixed arrays* means that the arrays lie at fixed addresses, where a buffer had to start at an input.
The last column says how it does now.

| Comparison | In the paper | Authors' checker here | Before | Now |
| --- | --- | --- | --- | --- |
| paper_example * | proved | proved, 9 s | proved | not run yet |
| strlen * | proved | not run | no contract for a string | not run yet |
| aplas17 * | proved | proved, 8 min | `mov` at +0x28 on the left; `mov` at +0x4 on the right; fixed arrays | not run yet |
| s000-gcc * | proved | not run | `movdqa` at +0xe on the right; fixed arrays | not run yet |
| s000-llvm * | proved | not run | `movdqa` at +0x30 on the right; fixed arrays | not run yet |
| s1112-gcc * | proved | not run | `movdqa` at +0x1a on the right; fixed arrays | not run yet |
| s1112-llvm | proved | not run | `movdqa` at +0x4d on the right; fixed arrays | not run yet |
| s112-gcc | proved | not run | `movdqu` at +0x50 on the right; fixed arrays | not run yet |
| s112-llvm | proved | not run | fixed arrays | not run yet |
| s121-gcc * | proved | not run | `movdqu` at +0x32 on the right; fixed arrays | not run yet |
| s121-llvm * | proved | not run | `movdqu` at +0x40 on the right; fixed arrays | not run yet |
| s1221-gcc * | proved | not run | `movdqa` at +0xf on the right; fixed arrays | not run yet |
| s1221-llvm * | proved | not run | `movdqa` at +0x30 on the right; fixed arrays | not run yet |
| s122-gcc | proved | not run | `add` at +0x31 on the right; fixed arrays | not run yet |
| s122-llvm | proved | not run | fixed arrays | not run yet |
| s1251-gcc * | proved | not run | `movdqa` at +0x20 on the right; fixed arrays | not run yet |
| s1251-llvm | proved | not run | `movdqa` at +0x40 on the right; fixed arrays | not run yet |
| s127-gcc | proved | not run | `movdqa` at +0x32 on the right; fixed arrays | not run yet |
| s127-llvm | proved | not run | fixed arrays | not run yet |
| s1281-gcc | proved | not run | `pcmpeqd` at +0xe on the right; fixed arrays | not run yet |
| s1281-llvm | proved | not run | `pcmpeqd` at +0x32 on the right; fixed arrays | not run yet |
| s1351-gcc * | proved | not run | `movdqa` at +0x14 on the right; fixed arrays | not run yet |
| s1351-llvm * | proved | not run | `movdqa` at +0x60 on the right; fixed arrays | not run yet |
| s162-gcc | proved | not run | `movdqu` at +0x32 on the right; fixed arrays | not run yet |
| s162-llvm | proved | not run | `movdqu` at +0x40 on the right; fixed arrays | not run yet |
| s173-gcc * | proved | not run | `movdqa` at +0x38 on the right; fixed arrays | not run yet |
| s173-llvm | proved | not run | `movdqa` at +0xa0 on the right; fixed arrays | not run yet |
| s176-gcc | proved | not run | `movd` at +0x8f on the right; fixed arrays | not run yet |
| s176-llvm | proved | not run | fixed arrays | not run yet |
| s2244-gcc * | proved | not run | `movdqa` at +0x32 on the right; fixed arrays | not run yet |
| s2244-llvm | proved | not run | `movdqa` at +0x40 on the right; fixed arrays | not run yet |
| s243-gcc | proved | not run | fixed arrays | not run yet |
| s243-llvm | proved | not run | `movdqa` at +0x40 on the right; fixed arrays | not run yet |
| s251-gcc | proved | not run | `movdqa` at +0x20 on the right; fixed arrays | not run yet |
| s251-llvm | proved | not run | `movdqa` at +0x30 on the right; fixed arrays | not run yet |
| s3251-gcc | proved | not run | `movdqa` at +0x36 on the right; fixed arrays | not run yet |
| s3251-llvm | proved | not run | `mov` at +0xb on the right; fixed arrays | not run yet |
| s351-gcc | timed out | not run | `mov` at +0x0 on the left; `mov` at +0x3 on the right; fixed arrays | not run yet |
| s351-llvm | proved | not run | `mov` at +0x0 on the left; `mov` at +0xd on the right; fixed arrays | not run yet |
| s452-gcc | proved | not run | `pxor` at +0x17 on the left; `movdqa` at +0xe on the right; fixed arrays | not run yet |
| s452-llvm | proved | not run | `pxor` at +0x17 on the left; `cvtsi2ss` at +0x10 on the right; fixed arrays | not run yet |
| s453-gcc | proved | not run | `movdqa` at +0xe on the right; fixed arrays | not run yet |
| s453-llvm | proved | not run | fixed arrays | not run yet |
| sum1d-gcc | proved | not run | `pxor` at +0xe on the right; fixed arrays | not run yet |
| sum1d-llvm | proved | not run | `pxor` at +0x30 on the right; fixed arrays | not run yet |
| vdotr-gcc | proved | not run | `pxor` at +0xe on the right; fixed arrays | not run yet |
| vdotr-llvm | proved | not run | `pxor` at +0x30 on the right; fixed arrays | not run yet |
| vpvpv-gcc * | proved | not run | `movdqa` at +0x20 on the right; fixed arrays | not run yet |
| vpvpv-llvm | proved | not run | `movdqa` at +0x30 on the right; fixed arrays | not run yet |
| vpv-gcc * | proved | not run | `movdqa` at +0x20 on the right; fixed arrays | not run yet |
| vpv-llvm | proved | not run | `movdqa` at +0x30 on the right; fixed arrays | not run yet |
| vpvts-gcc | proved | not run | `movd` at +0x14 on the right; fixed arrays | not run yet |
| vpvts-llvm | proved | not run | `movd` at +0x30 on the right; fixed arrays | not run yet |
| vpvtv-gcc * | proved | not run | `movdqa` at +0x20 on the right; fixed arrays | not run yet |
| vpvtv-llvm | proved | not run | `movdqa` at +0x30 on the right; fixed arrays | not run yet |
| vtv-gcc * | proved | not run | `movdqa` at +0x20 on the right; fixed arrays | not run yet |
| vtv-llvm | proved | not run | `movdqa` at +0x30 on the right; fixed arrays | not run yet |
| vtvtv-gcc * | proved | not run | `movdqa` at +0x20 on the right; fixed arrays | not run yet |
| vtvtv-llvm | proved | not run | `movdqa` at +0x30 on the right; fixed arrays | not run yet |

\* one of the authors' public comparisons, which gate B requires.
