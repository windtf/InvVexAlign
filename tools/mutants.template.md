# One wrong bit at a time

A verifier that says yes too easily is worse than none. This page tries to catch `aligncheck` at it.

Take the machine code of `flip_pairs` and flip one bit. Does it still do the same as `flip_words`? Ask this for every bit, on both instruction sets. That makes {{total}} mutants. `make mutants` asks again and rewrites this page, which took {{minutes}} minutes on {{cores}} cores.

To make it harder, the verifier gets no test run longer than {{short}} words. If a mutant goes wrong only later, the proof has to notice.

The judge is the Unicorn emulator. It runs each mutant {{runs}} times, on up to {{long}} words. It checks the buffer and the bytes around it, every load and store, the return address, the stack pointer, and the registers that a function must preserve. It does not share the lifter.

{{verdicts}}

The numbers in bold would be bugs: proofs about broken code in the first row, and alarms about working code in the second.

## Where it did not know

{{reasons}}

Most of these mutants are broken, but not in a way that counts as `DIFFERENT`. That verdict needs two runs that both return, with different results. A flipped bit often makes the code load, store or jump where it must not, and such a run has no result to compare.

These {{missed}} still work, and the verifier could not tell:

{{why_missed}}

## What it proved

These {{proved}} mutants are as good as the original, for every length. {{padding}} of them changed the padding between two instructions, which does nothing before or after. These are the others:

{{changes}}
