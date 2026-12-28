# One wrong bit at a time

A verifier that says yes too easily is worse than none. This page tries to catch `aligncheck` at it.

Take the machine code of `flip_pairs` and flip one bit. Does it still do the same as `flip_words`? Ask this for every bit, on both instruction sets. That makes 744 mutants. `make mutants` asks again and rewrites this page, which took 10 minutes on 4 cores.

To make it harder, the verifier gets no test run longer than 7 words. If a mutant goes wrong only later, the proof has to notice.

The judge is the Unicorn emulator. It runs each mutant 114 times, on up to 20,001 words. It checks the buffer and the bytes around it, every load and store, the return address, the stack pointer, and the registers that a function must preserve. It does not share the lifter.

| Verdict | x86-64, works | x86-64, broken | AArch64, works | AArch64, broken |
| --- | ---: | ---: | ---: | ---: |
| `EQUIVALENT` | 63 | **0** | 9 | **0** |
| `DIFFERENT` | **0** | 37 | **0** | 100 |
| `UNKNOWN` | 8 | 252 | 1 | 274 |

The numbers in bold would be bugs: proofs about broken code in the first row, and alarms about working code in the second.

## Where it did not know

| Kind | x86-64 | AArch64 | For example |
| --- | ---: | ---: | --- |
| `safety` | 123 | 140 | safety failure in flip_pairs with B = 0x5f558959f4e0, N = 0: load of 4 bytes at +0x6 touches 0x5f558959f4e0, outside the public region |
| `unsupported` | 121 | 130 | unsupported behaviour in flip_pairs with B = 0x45dbb1a8fff0, N = 0: undecodable at +0x0 |
| `budget` | 11 | 0 | a run did not finish in flip_pairs with B = 0x59ce41795e20, N = 2: no return within 4000 blocks |
| `return` | 1 | 5 | a wrong return in flip_pairs with B = 0x59ce41795e20, N = 2: it goes to 0x488f14f7 and not back to its caller |
| `coverage` | 4 | 0 | incomplete coverage, cannot show that no state at n1 makes L take +0x10 -> +0x10 -> +0x1b while R takes no step |

Most of these mutants are broken, but not in a way that counts as `DIFFERENT`. That verdict needs two runs that both return, with different results. A flipped bit often makes the code load, store or jump where it must not, and such a run has no result to compare.

These 9 still work, and the verifier could not tell:

| ISA | Place | It was | It is | Why not |
| --- | --- | --- | --- | --- |
| x86-64 | `+0x0` | `test sil, 1` | the same in other bytes | unsupported behaviour in flip_pairs with B = 0x45dbb1a8fff0, N = 0: undecodable at +0x0 |
| x86-64 | `+0x8` | `add rdi, 4` | the same in other bytes | unsupported behaviour in flip_pairs with B = 0x478ea236560, N = 1: undecodable at +0x8 |
| x86-64 | `+0x16` | `nop word ptr cs:[rax + rax]` | `nop dword ptr cs:[rax + rax]` | unsupported behaviour in flip_pairs with B = 0x59ce41795e20, N = 2: undecodable at +0x16 |
| x86-64 | `+0x16` | `nop word ptr cs:[rax + rax]` | `nop dword ptr cs:[rax + rax]` | unsupported behaviour in flip_pairs with B = 0x59ce41795e20, N = 2: undecodable at +0x16 |
| x86-64 | `+0x16` | `nop word ptr cs:[rax + rax]` | `out 0x2e, al` | unsupported behaviour in flip_pairs with B = 0x59ce41795e20, N = 2: out at +0x16 |
| x86-64 | `+0x16` | `nop word ptr cs:[rax + rax]` | `bndmov xmmword ptr cs:[rax + rax], bnd0` | unsupported behaviour in flip_pairs with B = 0x59ce41795e20, N = 2: bndmov at +0x16 |
| x86-64 | `+0x24` | `add rcx, 2` | the same in other bytes | unsupported behaviour in flip_pairs with B = 0x59ce41795e20, N = 2: undecodable at +0x24 |
| x86-64 | `+0x2c` | `ret` | `no instruction` | unsupported behaviour in flip_pairs with B = 0x45dbb1a8fff0, N = 0: undecodable at +0x2c |
| AArch64 | `+0x2c` | `ret` | `br x30` | unsupported behaviour in flip_pairs with B = 0x45dbb1a8fff0, N = 0: br at +0x2c |

## What it proved

These 72 mutants are as good as the original, for every length. 49 of them changed the padding between two instructions, which does nothing before or after. These are the others:

| ISA | Place | It was | It is |
| --- | --- | --- | --- |
| x86-64 | `+0x0` | `test sil, 1` | the same in other bytes |
| x86-64 | `+0x0` | `test sil, 1` | the same in other bytes |
| x86-64 | `+0x4` | `je 0xe` | `jbe 0xe` |
| x86-64 | `+0x8` | `add rdi, 4` | the same in other bytes |
| x86-64 | `+0x8` | `add rdi, 4` | `adc rdi, 4` |
| x86-64 | `+0x10` | `je 0x2c` | `jbe 0x2c` |
| x86-64 | `+0x10` | `je 0x2c` | `je 0x2a` |
| x86-64 | `+0x14` | `xor ecx, ecx` | the same in other bytes |
| x86-64 | `+0x20` | `not qword ptr [rdi + rcx*4]` | the same in other bytes |
| x86-64 | `+0x24` | `add rcx, 2` | the same in other bytes |
| x86-64 | `+0x24` | `add rcx, 2` | `add ecx, 2` |
| x86-64 | `+0x24` | `add rcx, 2` | `adc rcx, 2` |
| x86-64 | `+0x28` | `cmp eax, ecx` | `cmp ecx, eax` |
| x86-64 | `+0x2a` | `jne 0x20` | `ja 0x20` |
| AArch64 | `+0x4` | `ldr w8, [x0]` | `ldur w8, [x0]` |
| AArch64 | `+0x8` | `sub w1, w1, #1` | `subs w1, w1, #1` |
| AArch64 | `+0x8` | `sub w1, w1, #1` | `sub x1, x1, #1` |
| AArch64 | `+0xc` | `mvn w8, w8` | `mvn w8, w8, lsr #0` |
| AArch64 | `+0xc` | `mvn w8, w8` | `mvn w8, w8, asr #0` |
| AArch64 | `+0xc` | `mvn w8, w8` | `mvn x8, x8` |
| AArch64 | `+0x18` | `ldr x8, [x0]` | `ldur x8, [x0]` |
| AArch64 | `+0x20` | `mvn x8, x8` | `mvn x8, x8, lsr #0` |
| AArch64 | `+0x20` | `mvn x8, x8` | `mvn x8, x8, asr #0` |
