/* Small functions that the processor stops for some inputs.
 *
 * An operand of 16 bytes may have to lie at a multiple of 16, and a division may have no result.
 * tests/integration/test_faults.py says which two functions end alike. AArch64 loads and stores 16 bytes anywhere.
 */

#define FUNCTION(name, body) __asm__(".globl " #name "\n.type " #name ", %function\n" #name ":\n" body "\n.size " #name ", . - " #name)

#ifdef __x86_64__

/* Sixteen bytes from P to Q. Both places have to be aligned, one of them, or none. */
FUNCTION(copy, "movaps (%rdi), %xmm0\n movaps %xmm0, (%rsi)\n ret");
FUNCTION(copy_again, "movdqa (%rdi), %xmm3\n movdqa %xmm3, %xmm1\n movapd %xmm1, (%rsi)\n ret");
FUNCTION(copy_from_anywhere, "movups (%rdi), %xmm0\n movaps %xmm0, (%rsi)\n ret");
FUNCTION(copy_to_anywhere, "movaps (%rdi), %xmm0\n movups %xmm0, (%rsi)\n ret");
FUNCTION(copy_anything, "movups (%rdi), %xmm0\n movups %xmm0, (%rsi)\n ret");
FUNCTION(copy_the_next, "movaps 16(%rdi), %xmm0\n movaps %xmm0, (%rsi)\n ret");

/* The same with a test for the places first, and a way out. */
FUNCTION(copy_if_aligned,
         "movl %edi, %eax\n orl %esi, %eax\n testb $15, %al\n jne 1f\n"
         "movups (%rdi), %xmm0\n movups %xmm0, (%rsi)\n 1: ret");

/* N times sixteen bytes, by index and by pointer. */
FUNCTION(copy_all,
         "xorl %eax, %eax\n testq %rdx, %rdx\n je 2f\n"
         "1: movaps (%rdi, %rax), %xmm0\n movaps %xmm0, (%rsi, %rax)\n addq $16, %rax\n subq $1, %rdx\n jne 1b\n"
         "2: ret");
FUNCTION(copy_all_by_pointer,
         "testq %rdx, %rdx\n je 2f\n"
         "1: movapd (%rdi), %xmm5\n movapd %xmm5, (%rsi)\n addq $16, %rdi\n addq $16, %rsi\n decq %rdx\n jne 1b\n"
         "2: ret");
FUNCTION(copy_all_from_anywhere,
         "testq %rdx, %rdx\n je 2f\n"
         "1: movupd (%rdi), %xmm5\n movapd %xmm5, (%rsi)\n addq $16, %rdi\n addq $16, %rsi\n decq %rdx\n jne 1b\n"
         "2: ret");

/* X / Y, which stops the function if Y is zero. */
FUNCTION(divide, "movl %edi, %eax\n xorl %edx, %edx\n divl %esi\n ret");
FUNCTION(divide_wider, "movl %edi, %eax\n movl %esi, %ecx\n xorl %edx, %edx\n divq %rcx\n ret");
FUNCTION(divide_or_zero, "xorl %eax, %eax\n testl %esi, %esi\n je 1f\n movl %edi, %eax\n xorl %edx, %edx\n divl %esi\n 1: ret");
FUNCTION(remainder, "movl %edi, %eax\n xorl %edx, %edx\n divl %esi\n movl %edx, %eax\n ret");
/* The smallest number divided by -1 has no result, either. */
FUNCTION(divide_signed, "movl %edi, %eax\n cltd\n idivl %esi\n ret");
FUNCTION(divide_signed_wider, "movslq %edi, %rax\n movslq %esi, %rcx\n cqto\n idivq %rcx\n ret");

/* The divisor is in memory. The processor has loaded it when it finds out that there is no result. */
FUNCTION(divide_words, "movl (%rdi), %eax\n xorl %edx, %edx\n divl 4(%rdi)\n ret");
FUNCTION(divide_words_or_zero, "xorl %eax, %eax\n movl 4(%rdi), %ecx\n testl %ecx, %ecx\n je 1f\n movl (%rdi), %eax\n xorl %edx, %edx\n divl %ecx\n 1: ret");

/* Two reasons to stop, in either order: a signal for each. */
FUNCTION(load_then_divide, "movaps (%rdi), %xmm0\n movl $100, %eax\n xorl %edx, %edx\n divl %esi\n movd %xmm0, %ecx\n addl %ecx, %eax\n ret");
FUNCTION(load_then_divide_again, "movdqa (%rdi), %xmm1\n xorl %edx, %edx\n movl $100, %eax\n divl %esi\n movd %xmm1, %edx\n leal (%rax, %rdx), %eax\n ret");
FUNCTION(divide_then_load, "movl $100, %eax\n xorl %edx, %edx\n divl %esi\n movaps (%rdi), %xmm0\n movd %xmm0, %ecx\n addl %ecx, %eax\n ret");

/* A fault that no input avoids. */
FUNCTION(always_stopped, "xorl %ecx, %ecx\n movl %edi, %eax\n xorl %edx, %edx\n divl %ecx\n ret");

#else

FUNCTION(copy, "ldr q0, [x0]\n str q0, [x1]\n ret");

#endif
