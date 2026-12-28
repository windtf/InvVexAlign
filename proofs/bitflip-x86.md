# One word per round against two, both on x86-64

This page explains the proof in [`bitflip-x86/`](bitflip-x86) file by file. One command wrote those files, and nobody has edited them:

```bash
aligncheck verify cases/bitflip-x86.toml --out proofs/bitflip-x86
```

You can check them before you read on:

```bash
aligncheck recheck proofs/bitflip-x86 --regenerate
```

**L** is the left function, `flip_words`. **R** is the right one, `flip_pairs`. `B` is the address of the buffer and `N` is the number of 32-bit words in it.

## What is claimed

`result.json` makes two claims. *If either function returns, the other returns too, with the same observable result.* And *both functions return*. They hold for every `B` and `N` that the contract in `case.json` allows. The buffer has to start at a multiple of 4, end before the address space does, and keep clear of the code and the stacks.

## The two functions

`functions/` has the code of both, block by block. A location such as `+0x10` counts bytes from the start of a function. Here is all of it but the padding:

```text
L, flip_words                          R, flip_pairs

+0x0   test esi, esi                   +0x0   test sil, 1
+0x2   je +0x1b                        +0x4   je +0xe
+0x4   mov eax, esi                    +0x6   not dword ptr [rdi]
+0x6   xor ecx, ecx                    +0x8   add rdi, 4
+0x10  not dword ptr [rdi + rcx*4]     +0xc   dec esi
+0x13  inc rcx                         +0xe   test esi, esi
+0x16  cmp rax, rcx                    +0x10  je +0x2c
+0x19  jne +0x10                       +0x12  mov eax, esi
+0x1b  ret                             +0x14  xor ecx, ecx
                                       +0x20  not qword ptr [rdi + rcx*4]
                                       +0x24  add rcx, 2
                                       +0x28  cmp eax, ecx
                                       +0x2a  jne +0x20
                                       +0x2c  ret
```

The compiler has been creative. The source of `flip_pairs` counts the remaining words down and moves a pointer along. The machine code counts `rcx` up and keeps the pointer still. No register in R holds the number of words left. The tool never sees the source, so it has to find a relation between the registers that are there.

## What the lifter makes of a block

This is what R's loop does in one round, from `functions/right.json`. Everything is a formula over the registers at the start of the block.

```json from=functions/right.json
     "kind": "load",
     "at": "+0x20",
     "region": "public",
     "address": "(bvadd rdi (bvshl rcx #x0000000000000002))",
     "size": 8,
     "result": "load0"
...
     "kind": "store",
     "at": "+0x20",
     "region": "public",
     "address": "(bvadd rdi (bvshl rcx #x0000000000000002))",
     "size": 8,
     "value": "(bvnot load0)"
```

It loads eight bytes from `rdi + 4*rcx`, and stores them back inverted. The address stays a formula, so whatever is proved about it holds for every address.

The block has two exits. One goes round again:

```json from=functions/right.json
     "target": "+0x20",
     "guard": "(not (= $0 $1))",
     "after": 2,
     "registers": {
      "rcx": "(bvadd rcx #x0000000000000002)",
      "cc_op": "#x0000000000000007",
```

`$0` is the low half of `rax`, and `$1` is the low half of `rcx`, plus 2. `cc_op` is how VEX remembers the condition flags. It writes down which operation set them, here 7 for a 32-bit subtraction, and its operands next to it.

## How the runs line up

![The graph that the tool found](bitflip-x86/alignment.svg)

The tool ran both functions on 64 training inputs. Then it looked for an equation that picks out matching moments. The first one it tried was good:

```json from=alignment.json
 "predicate": "L.rdi + 4*L.rcx = R.rdi + 4*R.rcx and public memory is equal",
```

In words, both loops are about to touch the same address, and memory looks the same to both. Such moments at the heads of the two loops became node **n1**. Six edges connect it with the start and the end:

| Edge | It covers | What happens | Seen in a run of length | L's rows | R's rows |
| --- | --- | --- | ---: | ---: | ---: |
| e0 | `N` is even, but not 0 | both get ready for their loops | 2 | 0–3 | 0–4 |
| e1 | `N` is odd, and at least 3 | L goes round once while R handles the odd first word | 3 | 0–4 | 0–5 |
| e2 | `N` is 0 | both return at once | 0 | 0–3 | 0–4 |
| e3 | `N` is 1 | both flip the only word and return | 1 | 0–5 | 0–5 |
| e4 | more than two words are left | L goes round twice, R goes round once | 4 | 3–5 | 4–5 |
| e5 | two words are left | the same, and then both return | 2 | 3–6 | 4–6 |

A row is one block that a test run went through. The loop edge is e4. In the paper it is `bb` against `c′`. No one supplied that ratio. Its rows show it:

```console
$ aligncheck explain proofs/bitflip-x86 --edge e4
...
  L takes 2 blocks: +0x10 +0x10 +0x10
...
  R takes 1 block: +0x20 +0x20
...
    L row 3   +0x10    rax=0x4, rcx=0x0, cc_dep1=0x0
    L row 4   +0x10    rcx=0x1, cc_op=0x8, cc_dep1=0x4, cc_dep2=0x1, public writes=4 bytes
    L row 5   +0x10    rcx=0x2, cc_dep2=0x2, public writes=4 bytes
    R row 4   +0x20    rax=0x4, rcx=0x0, cc_dep1=0x0
    R row 5   +0x20    rcx=0x2, cc_op=0x7, cc_dep1=0x4, cc_dep2=0x2, public writes=8 bytes
```

L writes four bytes twice, and R writes eight bytes once. Without `--edge`, the command prints the rows of all six edges.

All of this is a guess with good examples behind it. The graph also describes 48 test runs that were held back, with lengths up to 32. It is still a guess.

## What always holds at n1

`invariants.json` has twelve facts about n1. They too began as guesses. The tool looked for linear equations, orderings, parity and equal memory, and kept whatever held in all 112 pairs of states that the training runs went through at n1.

| Fact | What the proof needs it for |
| --- | --- |
| `L.rax = N`, `L.rcx < N` | L still has words to do |
| `R.rcx = L.rcx + R.rax - N` | both have the same number of words left, as this says that `N - L.rcx = R.rax - R.rcx` |
| `R.rax is even`, `R.rcx is even` | that number is even, so neither side is ever left with a single word |
| `L.rdi + 4*L.rcx = R.rdi + 4*R.rcx` | both touch the same address next |
| `R.rdi = B + 4*N - 4*R.rax` | R's pointer is `B`, or `B + 4` after an odd first word |
| `R.rcx < N`, `R.rax <= N` | no sum here wraps around |
| `public memory is equal` | the loops have had the same effect so far |
| `L.rsp = L.rsp0`, `R.rsp = R.rsp0` | the return address is where the caller put it |

Another 51 guesses are true but follow from these, so they are listed as `implied` and left out of the queries. Two were dropped:

```json from=invariants.json
     "text": "L.rcx < R.rax",
     "reason": "can fail after e4"
```

This one is instructive. `L.rcx < R.rax` held in every run. But there is a state that satisfies all twelve facts and loses this one along e4: take `N = 6`, `L.rcx = 2`, `R.rcx = 0` and `R.rax = 4`. No run ever gets there, because `R.rax` is always `N` or `N - 1`. The twelve facts do not say so, and the proof does not need it. So the tool drops the fact and goes on. It does *not* conclude that the functions differ.

## What Bitwuzla was asked

There are 100 files in `obligations/`, one question in each. Four of them ask for an example of an allowed input, and expect `sat`. All others ask for a state in which something goes wrong, and expect `unsat`: there is none. The files that start at n1 all begin with the contract and the twelve facts. What differs is the end.

**Coverage.** Can L leave its loop after one more round?

```smt2 from=obligations/coverage-n1-0.smt2
; L goes from +0x10 to +0x1b
(assert (= L.rax (bvadd L.rcx #x0000000000000001)))
(check-sat)
```

It would take a single remaining word, and the facts say that the number is even. So the graph needs no edge for that. Eight such questions show that six edges are enough.

**Preservation.** Is memory still equal after e4? This is the question at the heart of the proof. First, what L does in the first of its two rounds:

```smt2 from=obligations/preservation-e4-9.smt2
(define-fun $14 () (_ BitVec 32) (bvnot (concat (concat (concat (select L.public $11) (select L.public $12)) (select L.public $13)) (select L.public $8))))
(define-fun $15 () (Array (_ BitVec 64) (_ BitVec 8)) (store (store (store (store L.public $8 ((_ extract 7 0) $14)) $13 ((_ extract 15 8) $14)) $12 ((_ extract 23 16) $14)) $11 ((_ extract 31 24) $14)))
```

`L.public` is an array with a byte for each of the 2⁶⁴ addresses. `$8` is the address `L.rdi + 4*L.rcx`, and `$13`, `$12` and `$11` are the next three. The first line reads four bytes, highest first because x86 is little-endian, and inverts them. The second line writes them back. The second round then reads from `$15`, not from `L.public`, so overlapping accesses come out right. R's eight bytes follow in the same style. The last assertion asks for a difference:

```smt2 from=obligations/preservation-e4-9.smt2
; goal: afterwards it is not true that public memory is equal
```

It compares both final memories at one address `k`, and nothing in the file says what `k` is. So `unsat` means that there is no difference at any address. A mutant that steps through memory correctly, but flips only half of the bits, would get past the other questions about this edge and be caught by this one.

**Safety.** Do R's eight bytes lie inside the buffer? `$9` is the address of the load. The buffer goes from `$0`, which is `B`, to `$1`, which is `B + 4*N`. All of them have 65 bits, so that nothing wraps around.

```smt2 from=obligations/safety-n1-R0-0.smt2
; goal: not so: R's 8-byte load at +0x20 stays in the public region
(assert (not (and (bvule $0 $9) (bvule (bvadd $9 #b00000000000000000000000000000000000000000000000000000000000001000) $1))))
```

This takes two remaining words, so it leans on parity again. It is asked about R alone. That L got this far is not used, since that would hide a stray access of R's.

**Rank.** Does the loop end?

```smt2 from=obligations/rank0-e4-falls.smt2
; goal: the rank does not fall
(assert (bvule (bvsub $7 L.rcx) (bvsub $7 $8)))
```

The rank is `N - L.rcx`, the number of words left. `$7` is `N`, and `$8` is `L.rcx + 2`. A second question shows that the rank is at least 2 before e4, so it never goes below zero and wraps around.

The other kinds are quick to state. *Exits* shows that the two ways out of each branch cover all cases. *Frame* shows that no byte outside the buffer changes. *Output* shows that, after e2, e3 and e5, the buffers are equal, both functions are back at their caller, and the stack pointer is restored. (`L.d = 1` is about the direction flag, which has to be clear.)

## Why this is a proof

Take any allowed input and let both functions run.

1. They begin at *start*, where its facts hold because the contract says so.
2. Whatever they do next follows one of the edges. That is coverage.
3. After the edge, the facts at its end hold. That is preservation. So step 2 applies again.
4. The only cycle is e4, and it moves both functions. So once one of them returns, the walk cannot go on for ever. It can only stop at *end*, and there the other has returned too.
5. At *end*, the caller sees the same. That is output.
6. The walk does get there, because the rank cannot fall for ever.

The test runs do not appear in this argument. They helped to find the graph and the facts, and then the proof did without them.

## What it rests on

`result.json` lists the assumptions. The important ones are that `functions/` says what the processor does, that valid memory can be used without a fault, and that nothing else touches it. The proof is about these two binaries, whose hashes are in `manifest.json`, and it says nothing about timing.
