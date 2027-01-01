# Where we do not follow a library

This project leaves the reading of machine code to libraries ([what comes from them](reuse.md)). Sometimes a
library is wrong, or has nothing to say, or says it in a way that a proof cannot use. This page lists all 63
such places. For each there is a smallest example and a question about it, and three parties answer: the
library with nothing of ours, somebody who can judge it, and our code. The library's answer is always another
one than the judge's. Ours is the judge's, or we refuse to answer.

`tools/exceptions.py` has the table, asks everybody and writes this page. The examples are in
`fixtures/src/exceptions.c`. `make exceptions` asks again. `tests/test_exceptions.py` does so too, and fails as
soon as a library gives the right answer, so that what we do instead can go. In the code, the number of a row
stands in a comment at each place that it is about.

The versions are VEX 10.0.10, Capstone 5.0.9, angr 10.0.10, archinfo 10.0.10, Unicorn 2.1.4, Bitwuzla 0.11.1.
"The processor" is the one that this page was written on, Intel Xeon Processor @ 2.10GHz. Its debug registers
show what an instruction loads and stores.

## VEX

VEX turns machine code into simple statements, and everything that the lifter knows starts with them.

| | Example | Question | VEX | The judge | We |
| --- | --- | --- | --- | --- | --- |
| X01 | `leaw 0x10(%rdi), %ax` | What is in ax if rdi is 0x10000? | cannot decode it | 0x10 (the processor) | the same |
| X02 | `popq %rcx` | What is in rcx if 0x1234 is on top of the stack? | cannot decode it | 0x1234 (the processor) | the same |
| X03 | `movq %xmm0, %xmm1` | What is in xmm1 if xmm0 holds 5 and 7? | cannot decode it | 0x5 (the processor) | the same |
| X04 | `addq $2, %rcx` | How many instructions come before it? | 0 | 1 (VEX, asked for one at a time) | the same |
| X05 | `paddd (%rdi), %xmm0` | What happens if rdi is 0x10004? | it goes on | SIGSEGV (the processor) | the same |
| X06 | `psllw (%rdi), %xmm0` | What does it load? | loads 8 bytes | loads 16 bytes (the processor) | the same |
| X07 | `vmovddup (%rdi), %ymm0` | What does it load? | loads 16 bytes | loads 32 bytes (the processor) | the same |
| X08 | `btsl %esi, %eax` | What does it load and store? | loads 5 bytes and stores 5 bytes | nothing (the processor) | the same |
| X09 | `btsl %esi, (%rdi)` | What does it load and store if esi is 35? | loads 1 byte and stores 1 byte | loads 4 bytes and stores 4 bytes (the processor) | the same |
| X10 | `btsq %rsi, %rsp` | What is in rsp if bit 63 of 0x7ff000000ff8 is set? | 0x7ff000000ff8 | 0x80007ff000000ff8 (the processor) | refuses it |
| X11 | `divl %esi` | What happens if edx and eax hold 2^32 and esi is 1? | it goes on | SIGFPE (the processor) | the same |
| X12 | `movups %xmm1, %xmm0` | What is in the upper half of ymm0 if it was 7? | 0x0 | 0x7 (the processor) | the same |
| X13 | `movss %xmm1, %xmm2` | What is the second number in xmm2 if it was 3, and 1 in xmm0? | 0x1 | 0x3 (the processor) | the same |
| X14 | `bsfl %esi, %eax` | What is in rax if it was 2^32 and esi is 0? | 0x0 | 0x100000000 (the processor) | anything |
| X15 | `shldw %cl, %si, %ax` | What is in ax after 0x1234, 0x5678 and a count of 17? | 0xacf0 | anything (Intel's manual) | the same |
| X16 | `vfnmadd231ss %xmm1, %xmm2, %xmm0` | What is 1 - 1 * 1? | 0x80000000 | 0x0 (the processor) | the same |
| X17 | `vfmaddsub231ps %xmm1, %xmm2, %xmm0` | What is the first number if the NaN 0x7fc00000 is subtracted from 0? | 0xffc00000 | 0x7fc00000 (the processor) | the same |
| X18 | `cvtsi2ssq %rsi, %xmm0` | What is 2^62 + 2^38 + 1 as a number of 32 bits? | 0x5e800000 | 0x5e800001 (the processor) | the same |
| X19 | `ldr x0, [sp]` | What happens if sp is 8 more than a multiple of 16? | it goes on | a fault (Arm's manual) | the same |
| X20 | `xchgl %eax, (%rdi)` | Can it run again before the next instruction does? | yes | no (the processor) | the same |
| X62 | `ldrsw x0, [x0], #8` | Is the number that it loads in x0 afterwards, or the new address? | the address | anything (Arm's manual) | refuses it |
| X63 | `shlxl %ecx, %esi, %eax` | What happens if a byte 0x66 comes first? | it goes on | SIGILL (the processor) | refuses it |

* **X01.** It cannot decode `lea` into a register of 16 bits. `undecoded.py` writes the statements, in VEX's own language. They are audited, executed and tested like those of VEX.
  * For `lea`, in `undecoded.py`.
  * It can go when VEX decodes the bytes 66 8d.
* **X02.** It cannot decode `pop` in the encoding that can also name memory, if that moves 16 bits or its target is a register after all. `undecoded.py` writes the statements, in VEX's own language. They are audited, executed and tested like those of VEX.
  * For `pop`, in `undecoded.py`.
  * It can go when VEX decodes the bytes 8f c1 and 66 8f.
* **X03.** It cannot decode `movq` between two vector registers in the encoding of a store. `undecoded.py` writes the statements, in VEX's own language. They are audited, executed and tested like those of VEX.
  * For `movq`, in `undecoded.py`.
  * It can go when VEX decodes the bytes 66 0f d6 c1.
* **X04.** One instruction that it cannot take can make it forget those before it. This one has a bit in its prefix that means nothing. If VEX returns nothing, the lifter asks for one instruction after the other. It cuts the code before the one that it then refuses.
  * For every instruction, in `lift.py`.
  * It can go when VEX returns what comes before such an instruction.
* **X05.** It does not say that a vector instruction faults if its operand in memory does not start at a multiple of 16. The lifter knows which instructions need such an address, and checks every load and store. Where VEX has a check of its own, ours has to be there too, or the instruction is refused.
  * For `addpd`, `addps`, `addsubpd`, `addsubps`, `andnpd`, `andnps`, `andpd`, `andps` and 121 more, in `instructions.py`, `semantics.py`.
  * It can go when VEX has a check for each of them.
* **X06.** It loads only the half of a count that matters. We load all of it, because the rest can lie outside the memory that a contract allows.
  * For `pslld`, `psllq`, `psllw`, `psrad`, `psraw`, `psrld`, `psrlq`, `psrlw` and 8 more, in `instructions.py`, `semantics.py`.
  * It can go when VEX loads 16 bytes for each of them.
* **X07.** It loads only the two numbers that matter. We load all of it, because the rest can lie outside the memory that a contract allows.
  * For `vmovddup`, in `instructions.py`, `semantics.py`.
  * It can go when VEX loads 32 bytes.
* **X08.** It puts a register into memory below the stack to get at one of its bits. The lifter changes the bit in the register, and leaves out the detour.
  * For `bt`, `btc`, `btr`, `bts`, in `instructions.py`, `semantics.py`.
  * It can go when VEX changes the bit in the register.
* **X09.** It loads and stores only the byte with the bit. The lifter loads and stores the whole operand.
  * For `bt`, `btc`, `btr`, `bts`, in `instructions.py`, `semantics.py`.
  * It can go when VEX loads and stores the whole operand.
* **X10.** It moves the stack pointer before it reads it, and changes a bit of another number. The lifter refuses these instructions for the stack pointer.
  * For `bt`, `btc`, `btr`, `bts`, in `instructions.py`.
  * It can go when VEX reads the stack pointer first.
* **X11.** It says that a division by zero faults, and not that a quotient can be too large. The lifter adds the condition, on the dividend and the divisor.
  * For `div`, `idiv`, in `instructions.py`, `operations.py`, `semantics.py`.
  * It can go when VEX has that condition.
* **X12.** In the encoding of a store it clears the upper half of the ymm register, and the processor leaves it alone. The lifter writes only the lower 16 bytes.
  * For `movdqu`, `movups`, in `instructions.py`, `semantics.py`.
  * It can go when VEX writes 16 bytes.
* **X13.** In the encoding of a store it takes the other three numbers from xmm0, whatever the target is. The lifter writes only the lower 4 bytes.
  * For `movss`, in `instructions.py`, `semantics.py`.
  * It can go when VEX writes 4 bytes.
* **X14.** Older editions of Intel's manual leave the result open if the source is zero. The present one says that the register stays as it is, except that some older processors clear its upper half after an operation on 32 bits. VEX always clears it. The result is an open value, and a proof takes it for anything at all.
  * For `bsf`, `bsr`, in `instructions.py`, `semantics.py`.
  * It can go when the older processors do not matter any more.
* **X15.** Intel's manual also leaves the result open if 16 bits are shifted by more than 16. VEX picks one. The result is an open value, and a proof takes it for anything at all.
  * For `shld`, `shrd`, in `instructions.py`, `semantics.py`.
  * It can go when the manual says what the result is.
* **X16.** It changes the sign of the result and not of the product. That is wrong for zero, for NaNs, and when numbers are rounded up or down. The lifter changes the sign of the product.
  * For `vfnmadd132pd`, `vfnmadd132ps`, `vfnmadd132sd`, `vfnmadd132ss`, `vfnmadd213pd`, `vfnmadd213ps`, `vfnmadd213sd`, `vfnmadd213ss` and 16 more, in `instructions.py`, `operations.py`, `semantics.py`.
  * It can go when VEX has an operation for each of them, or changes the sign of a factor.
* **X17.** It changes the sign of a NaN that is subtracted, and the processor does not. The lifter changes the sign of numbers only.
  * For `vfmaddsub132pd`, `vfmaddsub132ps`, `vfmaddsub213pd`, `vfmaddsub213ps`, `vfmaddsub231pd`, `vfmaddsub231ps`, `vfmsub132pd`, `vfmsub132ps` and 16 more, in `instructions.py`, `operations.py`, `semantics.py`.
  * It can go when VEX has an operation for each of them.
* **X18.** It converts an integer of 64 bits by way of a wider number, and rounds twice. The lifter makes one operation of the two.
  * For `cvtsi2ss`, `vcvtsi2ss`, in `semantics.py`.
  * It can go when VEX converts it in one step.
* **X19.** It does not say that an access by way of the stack pointer faults if that is not a multiple of 16. The lifter adds the condition. QEMU and Unicorn do not have it either.
  * For `ld1`, `ld1r`, `ldp`, `ldpsw`, `ldr`, `ldrb`, `ldrh`, `ldrsb` and 16 more, in `instructions.py`, `semantics.py`.
  * It can go when VEX has that condition.
* **X20.** It writes an exchange with memory as a loop that starts again if another thread was faster. No other thread is part of the model. The lifter takes it for a load and a store.
  * For `xchg`, in `semantics.py`.
  * It can go when the model has several threads, or VEX has another way to say it.
* **X62.** It takes a load that puts the loaded number where the address is, and moves the address on as well. It refuses most of the kind, but not all. The lifter refuses every load and store of this kind.
  * For `ldrsb`, `ldrsh`, `ldrsw`, in `instructions.py`.
  * It can go when VEX refuses them as well, or the manual says what comes out.
* **X63.** It reads past a prefix that has no business there, and so does Capstone. The processor takes none of these before a VEX prefix. The form of an instruction names the prefixes of its opcode. The lifter takes only those that an assembler has written in a tested example.
  * For every instruction, in `instructions.py`.
  * It can go when VEX and Capstone refuse what the processor refuses.

## Capstone

Capstone says which registers, flags and bytes of memory an instruction uses. VEX's statements have to agree with that, or the instruction is refused. So a mistake in Capstone's account would stop a good instruction, or let bad statements through.

| | Example | Question | Capstone | The judge | We |
| --- | --- | --- | --- | --- | --- |
| X21 | `pushq %rsi` | What does it load and store? | nothing | stores 8 bytes (the processor) | the same |
| X22 | `rolb (%rdi)` | What does it load and store? | loads 1 byte | loads 1 byte and stores 1 byte (the processor) | the same |
| X23 | `testl %esi, (%rdi)` | What does it load and store? | nothing | loads 4 bytes (the processor) | the same |
| X24 | `movups %xmm0, (%rdi)` | What does it load and store? | loads 16 bytes | stores 16 bytes (the processor) | the same |
| X25 | `comisd (%rdi), %xmm0` | What does it load? | loads 16 bytes | loads 8 bytes (the processor) | the same |
| X26 | `leaq 8(%rdi), %rax` | What does it load if nothing is at rdi? | loads 8 bytes | nothing (the processor) | the same |
| X27 | `vcvtpd2psx (%rdi), %xmm0` | Which registers does it write to? | none | xmm0 (the processor) | the same |
| X28 | `cmpxchgb %cl, %dl` | Which registers does it write to? | rdx | rax, rdx (the processor) | the same |
| X29 | `testl $1, %eax` | Which registers does it write to? | rax | none (the processor) | the same |
| X30 | `cmpltps %xmm1, %xmm0` | Which flags does it change? | AF, CF, OF, PF, SF, ZF | none (the processor) | the same |
| X31 | `cmc` | Which flags does it turn around? | none | CF (the processor) | the same |
| X32 | `imull %esi, %eax` | Is the sign flag defined? | yes | no (Intel's manual) | the same |
| X33 | `testl %esi, (%rdi)` | Which flags does it set, not counting AF, which the manual leaves open? | none | CF, OF, PF, SF, ZF (the processor) | the same |
| X34 | `lzcntl %esi, %eax` | Does it set the carry flag? | no | yes (the processor) | the same |
| X35 | `shll %cl, %eax` | Is the zero flag certain to be set if the count is in cl? | yes | no (the processor) | the same |
| X36 | `popcntl %esi, %eax` | Can every x86-64 processor run it? | yes | no (Unicorn, as a Core 2 Duo) | the same |
| X37 | `xlatb` | What does it load? | nothing | loads 1 byte (the processor) | refuses it |
| X38 | `cmp x0, x1` | Which registers does it write to? | x0 | none (Unicorn) | the same |
| X39 | `adds w0, w1, #1` | Which registers does it write to? | none | x0 (Unicorn) | the same |
| X40 | `str x1, [x0]` | What does it load and store? | loads and stores something | stores 8 bytes (Unicorn) | the same |

* **X21.** It does not count the stack as an operand. A table in `instructions.py` corrects it.
  * For `call`, `leave`, `pop`, `push`, `repz ret`, `ret`, in `instructions.py`.
  * It can go when Capstone lists the access.
* **X22.** It says that these only load. A table in `instructions.py` corrects it.
  * For `cmpxchg`, `rcl`, `rcr`, `rol`, `ror`, in `instructions.py`.
  * It can go when Capstone says so for each of them.
* **X23.** It names the operand, and does not say what happens to it. A table in `instructions.py` corrects it.
  * For `test`, `vcvtpd2ps`, in `instructions.py`.
  * It can go when Capstone says so for each of them.
* **X24.** It takes the store for a load. The first operand of a move from a vector register is stored to. A table in `instructions.py` has the others.
  * For `extractps`, `movhpd`, `movhps`, `movlpd`, `movlps`, `movq`, `movupd`, `movups` and 32 more, in `instructions.py`.
  * It can go when Capstone says so for each of them.
* **X25.** It says that the operand is twice as large as it is. A table in `instructions.py` corrects it.
  * For `comisd`, in `instructions.py`.
  * It can go when Capstone says 8.
* **X26.** It says that these load from an address that they only compute, or do not use at all. A table in `instructions.py` corrects it.
  * For `lea`, `nop`, in `decoding.py`, `instructions.py`.
  * It can go when Capstone says that they access nothing.
* **X27.** It does not say that the first operand is written to. A table in `instructions.py` corrects it.
  * For `vcvtpd2ps`, in `instructions.py`.
  * It can go when Capstone says so.
* **X28.** It leaves out the register that is compared, which gets the old value if they differ. `instructions.py` adds it.
  * For `cmpxchg`, in `instructions.py`.
  * It can go when Capstone says so.
* **X29.** It says that these write to a register that they only read. A table in `instructions.py` corrects it.
  * For `cdq (eax)`, `cqo (rax)`, `cwd (ax)`, `test (eax)`, in `instructions.py`.
  * It can go when Capstone does not say so for any of them.
* **X30.** It takes the comparison of vectors for one that sets flags. `instructions.py` leaves them out.
  * For `cmpeqpd`, `cmpeqps`, `cmpeqsd`, `cmpeqss`, `cmplepd`, `cmpleps`, `cmplesd`, `cmpless` and 24 more, in `instructions.py`.
  * It can go when Capstone says none.
* **X31.** It does not say that the carry flag is read. `instructions.py` adds it.
  * For `cmc`, in `instructions.py`.
  * It can go when Capstone says so.
* **X32.** It says that the sign flag is set, and Intel's manual leaves it open. `instructions.py` has the flags of the manual.
  * For `imul`, in `instructions.py`.
  * It can go when Capstone says that it is undefined.
* **X33.** It mentions no flags if one operand is in memory. `instructions.py` has the flags of the manual.
  * For `test`, in `instructions.py`.
  * It can go when Capstone says so.
* **X34.** It does not mention the carry flag. `instructions.py` adds it.
  * For `lzcnt`, in `instructions.py`.
  * It can go when Capstone says so.
* **X35.** The flags depend on the count, and a count of zero leaves them alone. Capstone does not say so. `instructions.py` works the flags out from the count, as the manual does.
  * For `rcl`, `rcr`, `rol`, `ror`, `sar`, `shl`, `shld`, `shr` and 1 more, in `instructions.py`.
  * It can go when Capstone tells flags that may be set from those that are.
* **X36.** It does not say that an older processor lacks the instruction. `instructions.py` adds the feature. The evidence names it, and a processor without it is not asked.
  * For `lzcnt`, `pabsb`, `pabsd`, `pabsw`, `palignr`, `popcnt`, `vcvtpd2dq`, `vcvtpd2ps` and 78 more, in `instructions.py`.
  * It can go when Capstone names the feature for each of them.
* **X37.** It does not say that some instructions use memory at all. `tracing.py` has a list of them, and gives no account of a run with one. The lifter does not accept any.
  * For `clzero`, `enter`, `int`, `int1`, `int3`, `into`, `iret`, `iretd` and 16 more, in `tracing.py`.
  * It can go when Capstone lists the access.
* **X38.** It takes the first operand of a comparison for the result. A table in `instructions.py` corrects it.
  * For `cmn`, `cmp`, `tst`, in `instructions.py`.
  * It can go when Capstone says none.
* **X39.** It leaves out the result, for some forms. A table in `instructions.py` corrects it.
  * For `adds`, `mov`, `smov`, `umov`, in `instructions.py`.
  * It can go when Capstone names it for each of them.
* **X40.** It calls every store both a load and a store, says nothing about a load from a fixed address, and never says how much. `instructions.py` works it out from the name and the registers.
  * For `ld1`, `ld1r`, `ldp`, `ldpsw`, `ldr`, `ldrb`, `ldrh`, `ldrsb` and 16 more, in `instructions.py`.
  * It can go when Capstone says so.

## angr

angr executes VEX's statements, with symbols in place of numbers.

| | Example | Question | angr | The judge | We |
| --- | --- | --- | --- | --- | --- |
| X41 | `pavgb %xmm1, %xmm0` | What is the average of 1 and 2? | does not know Iop_Avg8Ux16 | 0x2 (the processor) | the same |
| X42 | `psadbw %xmm1, %xmm0` | What is the distance of 1 and 3? | does not know amd64g_calculate_mmx_psadbw | 0x2 (the processor) | the same |
| X43 | `addss %xmm1, %xmm0` | What is 1 + 2^-149 if results are rounded up? | 0x3f800000 | 0x3f800001 (the processor) | the same |
| X44 | `subss %xmm1, %xmm0` | What is 1 minus the NaN 0x7fc00001? | 0xffc00001 | 0x7fc00001 (the processor) | the same |
| X45 | `cvttsd2si %xmm0, %eax` | What is 2^32 as an integer of 32 bits? | 0x0 | 0x80000000 (the processor) | the same |
| X46 | `sqrtps %xmm1, %xmm0` | What is the square root of 4? | does not know Iop_Sqrt32Fx4 | 0x40000000 (the processor) | the same |
| X47 | `movl (%rdi), %eax` | How many addresses can rdi hold after it, if nothing was known about it? | only one | more than one (the processor) | the same |
| X48 | `divl %esi` | Can it fault? | no | yes (the processor) | the same |
| X49 | `cset x0, eq` | Is 5 equal to 5, if an earlier block has compared them? | 0 | 1 (Unicorn) | the same |

* **X41.** It has no meaning for these operations on integers. `operations.py` has one.
  * For `Avg16Ux16`, `Avg16Ux8`, `Avg8Ux16`, `Avg8Ux32`, `Cls16x8`, `Cls32x4`, `Cls8x16`, `Cnt8x16` and 31 more, in `operations.py`.
  * It can go when angr knows them.
* **X42.** It has no meaning for a function that VEX calls. `operations.py` has one.
  * For `amd64g_calculate_mmx_psadbw`, in `operations.py`.
  * It can go when angr knows it.
* **X43.** It always rounds to the nearest number. VEX does not say that arithmetic uses the direction in the processor's control register. `floats.py` and `operations.py` have a meaning for every operation on floating-point numbers. That includes those that angr gets right, because its answers are terms about floats, and the proofs only know bits.
  * For `Add32F0x4`, `Add32Fx4`, `Add32Fx8`, `Add64F0x2`, `Add64Fx2`, `Add64Fx4`, `CmpEQ32F0x4`, `CmpEQ32Fx4` and 73 more, in `floats.py`, `operations.py`.
  * It can go when angr gets X43 to X46 right, and its answers have the bits of every NaN.
* **X44.** It turns the sign of a NaN around in a subtraction. As for X43.
  * For `Sub32F0x4`, `Sub32Fx4`, `Sub32Fx8`, `Sub64F0x2`, `Sub64Fx2`, `Sub64Fx4`, in `floats.py`, `operations.py`.
  * It can go when X43 can.
* **X45.** A number that is too large for an integer becomes 0. As for X43.
  * For `F32toI32Sx4`, `F32toI32Sx8`, `F64toI32S`, `F64toI64S`, in `floats.py`, `operations.py`.
  * It can go when X43 can.
* **X46.** It has no meaning for these operations on floating-point numbers. As for X43.
  * For `CmpUN32F0x4`, `CmpUN32Fx4`, `CmpUN64F0x2`, `CmpUN64Fx2`, `RecipEst32F0x4`, `RecipEst32Fx4`, `RecipEst32Fx8`, `Sqrt32Fx4` and 3 more, in `floats.py`, `operations.py`.
  * It can go when X43 can.
* **X47.** It picks one value for an address that is not a number. The memory in `semantics.py` keeps the address as it is, and writes down every load and store in order.
  * For every load and store, in `semantics.py`.
  * It can go when angr has a memory that never picks. The contract, section 5.3, leaves this part to the project.
* **X48.** It leaves out the way that a division by zero takes, and every other way that its solver takes for impossible. The engine in `semantics.py` writes down every way out with its condition, and lets the proof decide.
  * For every way out of a block, in `semantics.py`.
  * It can go when angr can return all of them with their conditions. The contract, section 5.3, leaves this part to the project.
* **X49.** It assumes that nothing special has set the flags, if it only knows that it was one of several operations. The engine in `semantics.py` asks angr about each operation that may have set them, and an unknown one is refused.
  * For `amd64g_calculate_condition`, `amd64g_calculate_rflags_all`, `amd64g_calculate_rflags_c`, `arm64g_calculate_condition`, `arm64g_calculate_flag_c`, `arm64g_calculate_flag_n`, `arm64g_calculate_flag_v`, `arm64g_calculate_flag_z` and 1 more, in `semantics.py`.
  * It can go when angr does so itself.

## archinfo

archinfo has the name, place and size of every register.

| | Example | Question | archinfo | The judge | We |
| --- | --- | --- | --- | --- | --- |
| X50 | `%rsp` | What are its lowest 8 bits called? | none | spl (Capstone) | the same |
| X51 | `%rsi` | What is its second byte called? | sih | none (Capstone) | the same |

* **X50.** It lacks some names. `tools/registers.py` adds them.
  * For `bp`, `sp`, `spl`, in `tools/registers.py`.
  * It can go when archinfo has them. The tool then stops with an error.
* **X51.** It has names that no processor has. `tools/registers.py` leaves them out. It also calls the stack pointer of AArch64 sp, and not xsp.
  * For `_bp`, `bph`, `dih`, `sih`, `xsp`, in `tools/registers.py`.
  * It can go when archinfo does not have them any more. The tool then stops with an error.

## Unicorn

Unicorn runs both functions again when the lifted code has found a difference. It has no part in a proof.

| | Example | Question | Unicorn | The judge | We |
| --- | --- | --- | --- | --- | --- |
| X52 | `vmovd (%rdi), %xmm0` | What is in the upper half of ymm0 if it was 7? | 0x7 | 0x0 (the processor) | does not ask it |
| X53 | `paddd (%rdi), %xmm0` | What happens if rdi is 0x10004? | it goes on | SIGSEGV (the processor) | does not ask it |
| X54 | `addss %xmm1, %xmm0` | What is the sum of the NaNs 0x7fc00001 and 0x7fc00002? | 0x7fc00002 | 0x7fc00001 (the processor) | does not ask it |
| X55 | `movl (%rdi), %eax` | What does it load if rdi is 2^52 + 0x10000, and 5 is at 0x10000? | 0x5 | SIGSEGV (the processor) | does not ask it |
| X57 | `blsil %esi, %ecx` | Is the carry flag set if esi is 5? | 0x0 | 0x1 (the processor) | does not ask it |
| X58 | `bextrl %esi, %edi, %eax` | Which four bits from bit 30 on does it take out of rdi = 2^32 + 2^30? | 0x5 | 0x1 (the processor) | does not ask it |
| X59 | `phaddw %xmm0, %xmm0` | What is in xmm0 if its eight numbers were 1, 2, 4, 8, 16, 32, 64 and 128? | 0x17f00ff00f0000f00c00030000c0003 | 0xc00030000c000300c00030000c0003 (the processor) | does not ask it |
| X60 | `pshufb %xmm1, %xmm0` | Is the upper half of ymm0 still 7? | no | yes (the processor) | does not ask it |
| X61 | `bsfl %esi, %eax` | What is in rax if it was 2^32 and esi is 0? | 0x0 | 0x100000000 (the processor) | does not ask it |

* **X52.** It does not know AVX, and takes some instructions for older ones that do something else. A replay decodes every block that ran, and Unicorn has no say if one has such an instruction. The processor has one, with `--native`.
  * For every instruction with a VEX prefix, in `engines.py`.
  * It can go when Unicorn is built from a newer QEMU.
* **X53.** It does not care whether an address is aligned. Only the processor can confirm such a fault.
  * For every run that ends in such a fault, in `engines.py`.
  * It can go when Unicorn checks it.
* **X54.** It does not pick the same NaN as a processor if there are two. Unicorn has no say about a run that combines two NaNs.
  * For every run that combines two NaNs, in `engines.py`.
  * It can go when Unicorn follows Intel's rule.
* **X55.** It drops the upper bits of an address without a word. Unicorn has no say about a run that uses such an address.
  * For every run with an address from 2^52 on, in `engines.py`.
  * It can go when Unicorn reports it.
* **X57.** It gives the opposite of the carry flag. Unicorn has no say about a run that has such an instruction. `engines.MISTAKES` lists them, and a test holds the list against the processor.
  * For `blsi`, in `engines.py`.
  * It can go when Unicorn is built from a newer QEMU.
* **X58.** It looks at the upper half of an operand of 32 bits. As for X57.
  * For `bextr`, in `engines.py`.
  * It can go when Unicorn is built from a newer QEMU.
* **X59.** It takes the wrong numbers if both operands are one register. As for X57.
  * For `phaddd`, `phaddsw`, `phaddw`, `phsubd`, `phsubsw`, `phsubw`, in `engines.py`.
  * It can go when Unicorn is built from a newer QEMU.
* **X60.** It changes the upper half of the register, and leaves another number there each time. Unicorn has no say about a run that has such an instruction if a result is wider than 128 bits.
  * For `pshufb`, in `engines.py`.
  * It can go when Unicorn is built from a newer QEMU.
* **X61.** It makes up a value where the manual leaves one to the processor. The lifted code has to make one up as well, and it takes the same. So a run keeps track of what comes of such a value, and nobody has a say about a result that does. The processor has none either, because the manual allows another one to give another value.
  * For every estimate and every undefined result, as in X14 and X15, in `engines.py`.
  * It can go when the manual says what comes out.

## Bitwuzla

Bitwuzla answers every question of a proof.

| | Example | Question | Bitwuzla | The judge | We |
| --- | --- | --- | --- | --- | --- |
| X56 | copy 32 bytes at once, or 4 bytes 8 times | Does it matter? | no answer | no (Bitwuzla, with more time) | the same |

* **X56.** Many loads and stores at addresses that may overlap take longer than the 60 seconds that a question gets. `aliasing.py` asks in two parts: whether some addresses always lie at the distances that they have in the solver's own examples, and then the same question with that knowledge. If the first part does not hold, the question is asked as it is.
  * For every question that compares memory, in `aliasing.py`.
  * It can go when Bitwuzla answers the question as it is in time.

## Is that all?

angr alone has run each of the 3,761 examples for x86-64 that the lifter accepts, from 3 states, next to the
processor. 3,273 come out the same, and 488 do not. Every one of those has an instruction that a row above is about:

| Rows | Examples that differ |
| --- | ---: |
| X43 | 270 |
| X17, X43 | 81 |
| X16, X43 | 71 |
| X41 | 27 |
| X42 | 9 |
| X01 | 5 |
| X02 | 4 |
| X14 | 4 |
| X17, X41, X43 | 3 |
| X41, X43 | 3 |
| X12 | 2 |
| X01, X17, X43 | 1 |
| X02, X16, X17, X43 | 1 |
| X02, X43 | 1 |
| X03 | 1 |
| X03, X42 | 1 |
| X13 | 1 |
| X15, X16, X43 | 1 |
| X16, X17, X43 | 1 |
| X42, X43 | 1 |

The other rows are about faults, about memory, about flags and about code that the lifter refuses, so they do not show in the
results of these examples. With our corrections, all 3,761 agree with the processor (`tests/test_instructions.py`), and
so does every load and store (`tests/test_tracing.py`).
