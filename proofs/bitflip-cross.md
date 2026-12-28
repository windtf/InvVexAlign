# One word per round on x86-64 against two on AArch64

This page explains the proof in [`bitflip-cross/`](bitflip-cross). It covers only what changes when the two functions run on different processors. [The x86-64 proof](bitflip-x86.md) introduces everything else, so read that one first.

```bash
aligncheck verify cases/bitflip-cross.toml --out proofs/bitflip-cross    # made it
aligncheck recheck proofs/bitflip-cross --regenerate                     # checks it
```

**L** is `flip_words` for x86-64, the same machine code as before. **R** is `flip_pairs` for AArch64. `B` is the address of the buffer and `N` is the number of 32-bit words in it.

## The functions have less in common

```text
L, flip_words, x86-64                  R, flip_pairs, AArch64

+0x0   test esi, esi                   +0x0   tbz w1, #0, +0x14
+0x2   je +0x1b                        +0x4   ldr w8, [x0]
+0x4   mov eax, esi                    +0x8   sub w1, w1, #1
+0x6   xor ecx, ecx                    +0xc   mvn w8, w8
+0x10  not dword ptr [rdi + rcx*4]     +0x10  str w8, [x0], #4
+0x13  inc rcx                         +0x14  cbz w1, +0x2c
+0x16  cmp rax, rcx                    +0x18  ldr x8, [x0]
+0x19  jne +0x10                       +0x1c  subs w1, w1, #2
+0x1b  ret                             +0x20  mvn x8, x8
                                       +0x24  str x8, [x0], #8
                                       +0x28  b.ne +0x18
                                       +0x2c  ret
```

They share no register, no flag and no instruction. Even their arguments and return addresses live in different places. So the proof cannot say that corresponding registers are equal. It has to say how one side's registers follow from the other's.

## Two blocks in one language

L's loop loads four bytes, inverts them and stores them back:

```json from=functions/left.json
     "address": "(bvadd rdi (bvshl rcx #x0000000000000002))",
     "size": 4,
     "value": "(bvnot load0)"
```

R's loop does the same with eight bytes at its moving pointer:

```json from=functions/right.json
     "address": "x0",
     "size": 8,
     "value": "(bvnot load0)"
```

After this step, the instruction set no longer matters. Both blocks are formulas over bit-vectors and arrays of bytes. The search, the proof rules and the solver see no difference between a formula that came from `not` and one that came from `mvn`. No part of the proof was written for this pair.

Here is what a round does to R's other registers:

```json from=functions/right.json
     "target": "+0x18",
     "guard": "(not (= $0 #x00000002))",
     "after": 2,
     "registers": {
      "x0": "(bvadd x0 #x0000000000000008)",
      "x1": "((_ zero_extend 32) (bvsub $0 #x00000002))",
```

`$0` is the low half of `x1`, which is what `w1` means. Writing to `w1` clears the high half, and the formula says so.

## The same graph

![The graph that the tool found](bitflip-cross/alignment.svg)

The matching moments are now picked out by another equation:

```json from=alignment.json
 "predicate": "L.rdi + 4*L.rcx = R.x0 and public memory is equal",
```

It says the same as before in other terms: both loops are about to touch the same address. The left side computes that address from a base and an index, the right side has it in a register.

There are again six edges, and they mean what they meant for x86-64:

| Edge | It covers | Seen in a run of length | L's rows | R's rows |
| --- | --- | ---: | ---: | ---: |
| e0 | `N` is even, but not 0 | 2 | 0–3 | 0–3 |
| e1 | `N` is odd, and at least 3 | 3 | 0–4 | 0–4 |
| e2 | `N` is 0 | 0 | 0–3 | 0–4 |
| e3 | `N` is 1 | 1 | 0–5 | 0–5 |
| e4 | more than two words are left | 4 | 3–5 | 3–4 |
| e5 | two words are left | 2 | 3–6 | 3–5 |

The loop edge is e4, two rounds of L against one of R:

```console
$ aligncheck explain proofs/bitflip-cross --edge e4
...
    L row 3   +0x10    rax=0x4, rcx=0x0, cc_dep1=0x0
    L row 4   +0x10    rcx=0x1, cc_op=0x8, cc_dep1=0x4, cc_dep2=0x1, public writes=4 bytes
    L row 5   +0x10    rcx=0x2, cc_dep2=0x2, public writes=4 bytes
    R row 3   +0x18
    R row 4   +0x18    x0=0x496278d60fc8, x1=0x2, x8=0x55555555aaaaaaaa, cc_op=0x3, cc_dep1=0x4, cc_dep2=0x2, cc_ndep=0x0, public writes=8 bytes
```

Look at `x1`. It goes from 4, the length of this run, down to 2, while `rcx` goes from 0 up to 2.

## The facts at n1

Seven facts are enough here:

| Fact | What the proof needs it for |
| --- | --- |
| `R.x1 = N - L.rcx (mod 2^32)` | R counts down what L counts up |
| `N + L.rcx = 0 (mod 2)` | an even number of words is left |
| `L.rdi + 4*L.rcx = R.x0` | both touch the same address next |
| `L.rax = N`, `L.rcx < N` | L still has words to do |
| `public memory is equal` | the loops have had the same effect so far |
| `L.rsp = L.rsp0` | L's return address is where the caller put it |

The paper gives the same relations for its own version of this example, in its Figure 6. The tool was not told any of them. It learned them from the test runs.

The first has `mod 2^32` for a reason. A 32-bit argument only fills the low half of `x1`. The calling convention lets the caller leave anything in the high half, and the tests put random bits there. So the fact is about the low halves:

```json from=invariants.json
     "text": "R.x1 = N - L.rcx (mod 2^32)",
     "term": "(= ((_ extract 31 0) R.x1) (bvsub N ((_ extract 31 0) L.rcx)))"
```

Does it survive one trip round e4? L has added 2 to `rcx` and R has subtracted 2 from `w1`. `$7` is `w1` before the trip, and `$8` is `rcx` after it.

```smt2 from=obligations/preservation-e4-4.smt2
; goal: afterwards it is not true that R.x1 = N - L.rcx (mod 2^32)
(assert (not (= (bvsub $7 #x00000002) (bvsub N ((_ extract 31 0) $8)))))
(check-sat)
```

Bitwuzla says `unsat`.

## Two ways to return

Each side is held to its own calling convention. On x86-64, the return address is on the stack, so L has to pop the right eight bytes and leave the stack pointer 8 higher. On AArch64, it is in `x30`, and R has to jump there:

```json from=invariants.json
   "text": "R returns to its caller",
   "term": "(= R.pc R.x30)"
```

R never touches its stack pointer, so there is no fact about it. The buffers are compared byte by byte, as before. Both processors are little-endian here, so one 8-byte store has the same effect as two 4-byte stores, low half first.

## What it adds up to

All 76 questions got the expected answer, and with them comes the same argument as for x86-64. The rank is `N - L.rcx` again, and it falls by 2 on each trip round e4. So for every `B` and `N` that the contract allows, both functions return, and they leave the same bytes in the buffer.
