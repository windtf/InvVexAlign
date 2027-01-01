/* Small functions whose equality rests on a promise about the whole run.
 *
 * The original has two such promises. With --bound it looks only at runs that enter each block a few
 * times, and with --verify_nacl every index register is a small number at each access to memory.
 * tests/integration/test_promises.py says which promise makes which two functions equal.
 */

#define FUNCTION(name, body) __asm__(".globl " #name "\n.type " #name ", %function\n" #name ":\n" body "\n.size " #name ", . - " #name)

#ifdef __x86_64__

/* The element of an array, by all of the index or by its low half. */
FUNCTION(load_element, "movl (%rdi, %rsi, 4), %eax\n ret");
FUNCTION(load_element_by_half, "movl %esi, %esi\n movl (%rdi, %rsi, 4), %eax\n ret");
FUNCTION(load_next_element, "movl %esi, %esi\n movl 4(%rdi, %rsi, 4), %eax\n ret");
FUNCTION(element_address, "leaq (%rdi, %rsi, 4), %rax\n ret");
FUNCTION(element_address_by_half, "movl %esi, %esi\n leaq (%rdi, %rsi, 4), %rax\n ret");

/* The sum of N elements that lie behind the index, once with a pointer and once with the index. */
FUNCTION(sum_by_index,
         "xorl %eax, %eax\n testl %edx, %edx\n je 2f\n"
         "1: addl (%rdi, %rsi), %eax\n leal 4(%rsi), %esi\n subl $1, %edx\n jne 1b\n"
         "2: ret");
FUNCTION(sum_by_pointer,
         "xorl %eax, %eax\n testl %edx, %edx\n je 2f\n addq %rsi, %rdi\n"
         "1: addl (%rdi), %eax\n addq $4, %rdi\n subl $1, %edx\n jne 1b\n"
         "2: ret");

/* How many bits of X are one? The second function is right up to two, and the third up to one. */
FUNCTION(count_ones,
         "xorl %eax, %eax\n testq %rdi, %rdi\n je 2f\n"
         "1: leaq -1(%rdi), %rcx\n addl $1, %eax\n andq %rcx, %rdi\n jne 1b\n"
         "2: ret");
FUNCTION(count_up_to_two,
         "xorl %eax, %eax\n xorl %ecx, %ecx\n leaq -1(%rdi), %rdx\n testq %rdi, %rdi\n setne %al\n"
         "testq %rdx, %rdi\n setne %cl\n addl %ecx, %eax\n ret");
FUNCTION(count_up_to_one, "xorl %eax, %eax\n testq %rdi, %rdi\n setne %al\n ret");

/* A loop that goes round at least twice. */
FUNCTION(two_or_three,
         "movl $1, %eax\n testl %edi, %edi\n jne 1f\n movl $2, %eax\n"
         "1: addl $1, %eax\n cmpl $3, %eax\n jbe 1b\n ret");

/* 1, but 2 if X is five. The second function never returns then. */
FUNCTION(two_at_five, "movl $1, %eax\n movl $2, %ecx\n cmpq $5, %rdi\n cmoveq %rcx, %rax\n ret");
FUNCTION(stuck_at_five, "movl $1, %eax\n cmpq $5, %rdi\n jne 2f\n 1: jmp 1b\n 2: ret");

/* The sum of the numbers below N, up and down. */
FUNCTION(sum_down,
         "xorl %eax, %eax\n testq %rdi, %rdi\n je 2f\n"
         "1: subq $1, %rdi\n addq %rdi, %rax\n testq %rdi, %rdi\n jne 1b\n"
         "2: ret");
FUNCTION(sum_down_again,
         "xorl %edx, %edx\n movq %rdi, %rcx\n testq %rcx, %rcx\n je 2f\n"
         "1: leaq -1(%rdx, %rcx), %rdx\n decq %rcx\n jne 1b\n"
         "2: movq %rdx, %rax\n ret");

/* Two numbers added, multiplied and subtracted, in either order. If both are NaNs, the first one comes out. */
FUNCTION(add_doubles, "movq %rdi, %xmm0\n movq %rsi, %xmm1\n addsd %xmm1, %xmm0\n movq %xmm0, %rax\n ret");
FUNCTION(add_doubles_again, "movq %rdi, %xmm0\n movq %rsi, %xmm1\n addsd %xmm0, %xmm1\n movq %xmm1, %rax\n ret");
FUNCTION(multiply_doubles, "movq %rdi, %xmm0\n movq %rsi, %xmm1\n mulsd %xmm1, %xmm0\n movq %xmm0, %rax\n ret");
FUNCTION(multiply_doubles_again, "movq %rdi, %xmm0\n movq %rsi, %xmm1\n mulsd %xmm0, %xmm1\n movq %xmm1, %rax\n ret");
FUNCTION(subtract_doubles, "movq %rdi, %xmm0\n movq %rsi, %xmm1\n subsd %xmm1, %xmm0\n movq %xmm0, %rax\n ret");
FUNCTION(subtract_doubles_again, "movq %rdi, %xmm0\n movq %rsi, %xmm1\n subsd %xmm0, %xmm1\n movq %xmm1, %rax\n ret");
FUNCTION(add_three, "movq %rdi, %xmm0\n movq %rsi, %xmm1\n movq %rdx, %xmm2\n addsd %xmm1, %xmm0\n addsd %xmm2, %xmm0\n movq %xmm0, %rax\n ret");
FUNCTION(add_three_again, "movq %rdi, %xmm0\n movq %rsi, %xmm1\n movq %rdx, %xmm2\n addsd %xmm2, %xmm1\n addsd %xmm1, %xmm0\n movq %xmm0, %rax\n ret");

/* N rounds of adding four numbers to four others in memory, one at a time and all at once. */
FUNCTION(add_floats,
         "testl %edx, %edx\n je 2f\n"
         "1: movss (%rdi), %xmm0\n addss (%rsi), %xmm0\n movss 4(%rdi), %xmm1\n addss 4(%rsi), %xmm1\n"
         "movss 8(%rdi), %xmm2\n addss 8(%rsi), %xmm2\n movss 12(%rdi), %xmm3\n addss 12(%rsi), %xmm3\n"
         "movss %xmm0, (%rdi)\n movss %xmm1, 4(%rdi)\n movss %xmm2, 8(%rdi)\n movss %xmm3, 12(%rdi)\n"
         "addq $16, %rdi\n addq $16, %rsi\n subl $1, %edx\n jne 1b\n"
         "2: ret");
FUNCTION(add_floats_at_once,
         "xorl %eax, %eax\n testl %edx, %edx\n je 2f\n"
         "1: movups (%rsi, %rax), %xmm0\n movups (%rdi, %rax), %xmm1\n addps %xmm1, %xmm0\n movups %xmm0, (%rdi, %rax)\n"
         "addq $16, %rax\n subl $1, %edx\n jne 1b\n"
         "2: ret");

/* The same number into each of N words. */
FUNCTION(fill,
         "testq %rsi, %rsi\n je 2f\n"
         "1: movl %edx, (%rdi)\n addq $4, %rdi\n subq $1, %rsi\n jne 1b\n"
         "2: ret");
FUNCTION(fill_by_index,
         "xorl %eax, %eax\n testq %rsi, %rsi\n je 2f\n"
         "1: movl %edx, (%rdi, %rax, 4)\n incq %rax\n cmpq %rsi, %rax\n jne 1b\n"
         "2: ret");

#else

FUNCTION(load_element, "ldr w0, [x0, x1, lsl #2]\n ret");
FUNCTION(load_element_by_half, "ldr w0, [x0, w1, uxtw #2]\n ret");

FUNCTION(count_ones,
         "mov w2, wzr\n cbz x0, 2f\n"
         "1: sub x1, x0, #1\n add w2, w2, #1\n ands x0, x0, x1\n b.ne 1b\n"
         "2: mov w0, w2\n ret");

#endif
