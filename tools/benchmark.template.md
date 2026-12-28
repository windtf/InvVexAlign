# Benchmark

This is what the tool did with every case in `cases/`, run once each, one after the other. `make report` repeats it and rewrites this file.

- Date: {{date}}
- Machine: {{machine}}
- Versions: {{tools}}
- Time for all cases: {{total}} s

## Verdicts

{{verdicts}}

What each case should give, and why, is written down in [`tests/matrix.toml`](../tests/matrix.toml).

## Case by case

*Test* is the row of the brief's test matrix that a case serves. *Time* is the whole command, about a second of which goes into loading angr. *SMT time* adds up the solver processes. Up to four run at once, so it can exceed the time. *Queries* counts every question to Bitwuzla, also those asked while searching for facts. *Proved* counts the obligations of the final attempt that hold, out of those it had. If a test run already settles the case, by a difference or a stray access, only the *entry* and *exits* questions have been asked, and they hold. *Predicates* counts the alignments tried. A run that ends earlier leaves a dash.

### x86-64 and x86-64

{{same}}

### x86-64 and AArch64

{{cross}}

## Obligations by type

{{obligations}}

Each count is followed by the solver's time for it in seconds. *All of* means every case of a pairing, whatever its verdict.

## Where the time goes

{{phases}}

*Refinement* throws out the guessed facts that do not hold, and then the ones that follow from others. *Proof* asks every remaining obligation afresh.

## Four things that are easy to mix up

A function that lifts is not yet proved, and a proof is not a test. Each function is counted once per column here, even if several cases use it.

{{levels}}

## The memory checks of Appendix A

The brief comes with a query of its own. It asks whether two 4-byte inversions can ever differ from one 8-byte inversion at the same address. A second file has the wrong mask, so there the answer has to change. `make appendix` asks both again.

{{appendix}}

## Approximations

There are none in a proof. An address is never replaced by a number: the lifter puts its own memory in the place of angr's, and a test fails if angr's concretization ever runs. An instruction that is not modelled exactly is refused.

The cases {{bounded}} are different. They use the bounded mode, which exists to debug the lifter. It fixes the buffer's address, lists every address that an access can have, and refuses more than 256. It never answers `EQUIVALENT`.

## What the lifter does not support

These functions contain an instruction that the lifter refuses. A refusal does not stop a proof. It adds one more place that the proof has to show to be out of reach.

{{unsupported}}

The instruction list was checked with small functions, at least one for every form of every accepted instruction. Each ran from 16 random states or more, once as lifted and once in the Unicorn emulator.

{{samples}}

{{refusals}}

These counts describe the samples and nothing more. They do not say what share of either instruction set the tool covers.
