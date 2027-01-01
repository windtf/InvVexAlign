/* Small functions whose results are related, but not equal.
 *
 * The case files of tests/integration/test_conditions.py say what holds between the two final states, and sometimes
 * what holds between the two states at entry as well. Then one pass through the bodies of two loops
 * is a comparison of its own: this is how a person writes down one step of a proof.
 */

#define FUNCTION(name, body) __asm__(".globl " #name "\n.type " #name ", %function\n" #name ":\n" body "\n.size " #name ", . - " #name)

#ifdef __x86_64__

FUNCTION(twice, "leaq (%rdi, %rdi), %rax\n ret");
FUNCTION(thrice, "leaq (%rdi, %rdi, 2), %rax\n ret");
/* This one is wrong for a single number. */
FUNCTION(thrice_but_at_seven, "leaq (%rdi, %rdi, 2), %rax\n cmpq $7, %rdi\n jne 1f\n incq %rax\n1: ret");
FUNCTION(thrice_with_a_dirty_half, "leaq (%rdi, %rdi, 2), %rax\n btsq $40, %rax\n ret");

/* Is the input zero? The answer is a flag, or a byte below seven bytes of something else. */
FUNCTION(zero_as_a_flag, "testq %rdi, %rdi\n ret");
FUNCTION(zero_as_a_byte, "testq %rdi, %rdi\n sete %al\n ret");
FUNCTION(not_zero_as_a_byte, "testq %rdi, %rdi\n setne %al\n ret");

/* Lanes in the other order. */
FUNCTION(add_lanes, "paddd %xmm1, %xmm0\n ret");
FUNCTION(add_lanes_backwards, "paddd %xmm1, %xmm0\n pshufd $0x1b, %xmm0, %xmm0\n ret");

/* The same loop with two step sizes. */
FUNCTION(count_ones, "xorl %eax, %eax\n testl %edi, %edi\n je 2f\n1: incq %rax\n decl %edi\n jne 1b\n2: ret");
FUNCTION(count_fours, "xorl %eax, %eax\n testl %edi, %edi\n je 2f\n1: addq $4, %rax\n decl %edi\n jne 1b\n2: ret");
FUNCTION(count_fours_and_a_five, "xorl %eax, %eax\n testl %edi, %edi\n je 2f\n incq %rax\n1: addq $4, %rax\n decl %edi\n jne 1b\n2: ret");

/* One of them writes one word more. */
FUNCTION(write_one, "movl %esi, (%rdi)\n ret");
FUNCTION(write_two, "movl %esi, (%rdi)\n movl %esi, 4(%rdi)\n ret");
FUNCTION(write_two_others, "movl %esi, (%rdi)\n movl $0, 4(%rdi)\n ret");

/* One pass through a loop, with an index or with a pointer. */
FUNCTION(pass_by_index, "addl (%rdi, %rcx, 4), %eax\n incq %rcx\n ret");
FUNCTION(pass_by_pointer, "addl (%rdi), %eax\n addq $4, %rdi\n ret");
FUNCTION(pass_by_long_pointer, "addl (%rdi), %eax\n addq $8, %rdi\n ret");

/* A value on the stack at the end, or in a register. */
FUNCTION(push_it, "pushq %rdi\n ret");
FUNCTION(move_it, "movq %rdi, %rax\n ret");
FUNCTION(push_another, "leaq 1(%rdi), %rcx\n pushq %rcx\n ret");

/* The end of a loop. The function says in %edx which way it went, so that a condition can be about one of them. */
FUNCTION(count_down, "decq %rcx\n jne 1f\n movl $1, %edx\n ret\n1: movl $2, %edx\n ret");
FUNCTION(count_down_again, "subq $1, %rcx\n movl $2, %edx\n jnz 1f\n movl $1, %edx\n1: ret");
FUNCTION(count_down_late, "movl $2, %edx\n testq %rcx, %rcx\n jnz 1f\n movl $1, %edx\n1: decq %rcx\n ret");
/* The carry flag at entry counts here. */
FUNCTION(add_the_carry, "adcq $0, %rcx\n ret");

#else

FUNCTION(twice, "lsl x0, x0, #1\n ret");
FUNCTION(thrice, "add x0, x0, x0, lsl #1\n ret");
FUNCTION(thrice_but_at_seven, "mov x1, x0\n add x0, x0, x0, lsl #1\n cmp x1, #7\n b.ne 1f\n add x0, x0, #1\n1: ret");
FUNCTION(count_ones, "mov w1, w0\n mov x0, #0\n cbz w1, 2f\n1: add x0, x0, #1\n subs w1, w1, #1\n b.ne 1b\n2: ret");
FUNCTION(count_fours, "mov w1, w0\n mov x0, #0\n cbz w1, 2f\n1: add x0, x0, #4\n subs w1, w1, #1\n b.ne 1b\n2: ret");
FUNCTION(zero_as_a_flag, "cmp x0, #0\n ret");
FUNCTION(write_one, "str w1, [x0]\n ret");
FUNCTION(write_two, "str w1, [x0]\n str w1, [x0, #4]\n ret");
FUNCTION(push_it, "str x0, [sp, #-16]!\n ret");
FUNCTION(move_it, "ret");

#endif
