/* The smallest examples for docs/exceptions.md: an instruction that some library reads wrongly, and a return.
 *
 * Where the assembler would choose another encoding, the bytes are written out.
 */

#define FUNCTION(name, body) __asm__(".globl " #name "\n.type " #name ", %function\n" #name ":\n" body "\n.size " #name ", . - " #name)

#ifdef __x86_64__

/* VEX cannot decode these. */
FUNCTION(leaw, "leaw 16(%rdi), %ax\n ret");
FUNCTION(popw, "pushw (%rdi)\n popw 8(%rdi)\n ret");
FUNCTION(popq, "pushq (%rdi)\n .byte 0x8f, 0xc1 # popq %rcx\n ret");
FUNCTION(movq, ".byte 0x66, 0x0f, 0xd6, 0xc1 # movq %xmm0, %xmm1\n ret");
/* A prefix with a bit that means nothing here. */
FUNCTION(addq, "movl $1, %eax\n .byte 0x4a, 0x83, 0xc1, 0x02 # addq $2, %rcx\n ret");

/* VEX's code for these is not what the processor does. */
FUNCTION(paddd, "paddd (%rdi), %xmm0\n ret");
FUNCTION(movaps, "movaps (%rdi), %xmm0\n ret");
FUNCTION(psllw, "psllw (%rdi), %xmm0\n ret");
FUNCTION(vmovddup, "vmovddup (%rdi), %ymm0\n ret");
FUNCTION(btsl_register, "btsl %esi, %eax\n ret");
FUNCTION(btsl_memory, "btsl %esi, (%rdi)\n ret");
FUNCTION(btsq_stack_pointer, "movq %rsp, %rcx\n btsq %rsi, %rsp\n movq %rsp, %rax\n movq %rcx, %rsp\n ret");
FUNCTION(divl, "divl %esi\n ret");
FUNCTION(movups_registers, "movups.s %xmm1, %xmm0\n ret");
FUNCTION(movss_registers, "movss.s %xmm1, %xmm2\n ret");
FUNCTION(bsfl, "bsfl %esi, %eax\n ret");
FUNCTION(shldw, "shldw %cl, %si, %ax\n ret");
FUNCTION(vfnmadd, "vfnmadd231ss %xmm1, %xmm2, %xmm0\n ret");
FUNCTION(vfmaddsub, "vfmaddsub231ps %xmm1, %xmm2, %xmm0\n ret");
FUNCTION(cvtsi2ss, "cvtsi2ssq %rsi, %xmm0\n ret");
FUNCTION(xchgl, "xchgl %eax, (%rdi)\n ret");

/* Capstone's account of these is wrong, or leaves something out. */
FUNCTION(pushq, "pushq %rsi\n popq %rax\n ret");
FUNCTION(rolb, "rolb (%rdi)\n ret");
FUNCTION(testl_memory, "testl %esi, (%rdi)\n ret");
FUNCTION(movups_memory, "movups %xmm0, (%rdi)\n ret");
FUNCTION(comisd, "comisd (%rdi), %xmm0\n ret");
FUNCTION(leaq, "leaq 8(%rdi), %rax\n ret");
FUNCTION(vcvtpd2ps, "vcvtpd2psx (%rdi), %xmm0\n ret");
FUNCTION(cmpxchgb, "cmpxchgb %cl, %dl\n ret");
FUNCTION(testl_constant, "testl $1, %eax\n ret");
FUNCTION(cmpltps, "cmpltps %xmm1, %xmm0\n ret");
FUNCTION(cmc, "cmc\n ret");
FUNCTION(imull, "imull %esi, %eax\n ret");
FUNCTION(lzcntl, "lzcntl %esi, %eax\n ret");
FUNCTION(shll, "shll %cl, %eax\n ret");
FUNCTION(popcntl, "popcntl %esi, %eax\n ret");
FUNCTION(xlatb, "xlatb\n ret");

/* angr does not know what these do, or has it wrong. */
FUNCTION(pavgb, "pavgb %xmm1, %xmm0\n ret");
FUNCTION(psadbw, "psadbw %xmm1, %xmm0\n ret");
FUNCTION(addss, "addss %xmm1, %xmm0\n ret");
FUNCTION(subss, "subss %xmm1, %xmm0\n ret");
FUNCTION(cvttsd2si, "cvttsd2si %xmm0, %eax\n ret");
FUNCTION(sqrtps, "sqrtps %xmm1, %xmm0\n ret");
FUNCTION(movl, "movl (%rdi), %eax\n ret");

/* No assembler writes this: a prefix that has no business there. */
FUNCTION(shlxl, ".byte 0x66\n shlxl %ecx, %esi, %eax\n ret");

/* Unicorn takes this for its older relative. */
FUNCTION(vmovd, "vmovd (%rdi), %xmm0\n ret");

/* Unicorn knows these, and gives something else than the processor. */
FUNCTION(blsil, "blsil %esi, %ecx\n setc %al\n ret");
FUNCTION(bextrl, "bextrl %esi, %edi, %eax\n ret");
FUNCTION(phaddw, "phaddw %xmm0, %xmm0\n ret");
FUNCTION(pshufb, "pshufb %xmm1, %xmm0\n ret");

#else

FUNCTION(ldr_stack, "ldr x0, [sp]\n ret");
FUNCTION(cmp, "cmp x0, x1\n ret");
FUNCTION(adds, "adds w0, w1, #1\n ret");
FUNCTION(str, "str x1, [x0]\n ret");
FUNCTION(uqxtn, "uqxtn v0.8b, v1.8h\n ret");
/* No assembler writes this: ldrsw x0, [x0], #8. */
FUNCTION(ldrsw, ".inst 0xb8808400\n ret");
/* The flags are tested in another block than the one that sets them. */
FUNCTION(cset, "cmp x0, x1\n b 1f\n 1: cset x0, eq\n ret");

#endif
