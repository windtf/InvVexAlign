/* Pieces of code that do not end as a function should, and loops whose end random inputs seldom reach.
 *
 * Some of these lose their stack pointer or their return address, or write above their own frame.
 * The original compares such pieces, too, because its claim ends just before the return.
 * tests/integration/test_endings.py says which of them are equal, and under which contract.
 */

#define FUNCTION(name, body) __asm__(".globl " #name "\n.type " #name ", %function\n" #name ":\n" body "\n.size " #name ", . - " #name)

#ifdef __x86_64__

/* X, also left on the stack. The third function leaves the stack pointer 8 bytes lower. */
FUNCTION(leave_on_top, "movq %rdi, %rax\n pushq %rdi\n ret");
FUNCTION(leave_by_moving, "movq %rdi, -8(%rsp)\n leaq -8(%rsp), %rsp\n movq (%rsp), %rax\n ret");
FUNCTION(leave_lower, "movq %rdi, %rax\n pushq %rdi\n pushq %rdi\n ret");

/* 2 X. The first function has two ways out, and the second one throws its return address away. */
FUNCTION(twice_by_cases, "testq %rdi, %rdi\n jne 1f\n xorl %eax, %eax\n ret\n 1: leaq (%rdi, %rdi), %rax\n ret");
FUNCTION(twice_and_lost, "leaq (%rdi, %rdi), %rax\n addq $8, %rsp\n ret");
FUNCTION(twice_but_at_five, "leaq (%rdi, %rdi), %rax\n cmpq $5, %rdi\n jne 1f\n decq %rax\n ret\n 1: ret");

/* X, by way of the caller's part of the stack, or over the return address, or directly. */
FUNCTION(keep_above, "movq %rdi, 8(%rsp)\n movq 8(%rsp), %rax\n ret");
FUNCTION(keep_over_the_return, "movq %rdi, (%rsp)\n movq (%rsp), %rax\n ret");
FUNCTION(keep, "movq %rdi, %rax\n ret");

/* What the caller has left on the stack. */
FUNCTION(read_above, "movq 8(%rsp), %rax\n ret");
FUNCTION(read_above_again, "leaq 16(%rsp), %rcx\n movq -8(%rcx), %rax\n ret");

/* The address of the first word that is zero, from P on. The third function never looks at the first word. */
FUNCTION(find_zero, "movq %rdi, %rax\n 1: cmpl $0, (%rax)\n je 2f\n addq $4, %rax\n jmp 1b\n 2: ret");
FUNCTION(find_zero_by_index,
         "xorl %ecx, %ecx\n 1: movl (%rdi, %rcx, 4), %edx\n addq $1, %rcx\n testl %edx, %edx\n jne 1b\n"
         "leaq -4(%rdi, %rcx, 4), %rax\n ret");
FUNCTION(find_zero_late, "movq %rdi, %rax\n 1: addq $4, %rax\n cmpl $0, (%rax)\n jne 1b\n ret");

/* Ones in the first N bytes from P on, for an N of 32 bits. The third function looks at all 64 to see if N is too large. */
FUNCTION(fill_by_index,
         "xorl %ecx, %ecx\n testl %esi, %esi\n je 2f\n"
         "1: movb $1, (%rdi, %rcx)\n addl $1, %ecx\n cmpl %ecx, %esi\n jne 1b\n"
         "2: ret");
FUNCTION(fill_by_pointer,
         "movl %esi, %eax\n testl %esi, %esi\n je 2f\n addq %rdi, %rax\n"
         "1: movb $1, (%rdi)\n addq $1, %rdi\n cmpq %rax, %rdi\n jne 1b\n"
         "2: ret");
FUNCTION(fill_unless_large,
         "cmpq $0x7fffffff, %rsi\n ja 2f\n testl %esi, %esi\n je 2f\n"
         "1: movb $1, (%rdi)\n addq $1, %rdi\n subl $1, %esi\n jne 1b\n"
         "2: ret");

#else

FUNCTION(leave_on_top, "str x0, [sp, -16]!\n ret");
FUNCTION(leave_by_moving, "sub sp, sp, 16\n str x0, [sp]\n ldr x0, [sp]\n ret");
FUNCTION(leave_lower, "str x0, [sp, -32]!\n ret");

FUNCTION(twice_by_cases, "cbnz x0, 1f\n mov x0, xzr\n ret\n 1: add x0, x0, x0\n ret");
FUNCTION(twice_and_lost, "add x0, x0, x0\n mov x30, x0\n ret");
FUNCTION(twice_but_at_five, "cmp x0, 5\n add x0, x0, x0\n b.ne 1f\n sub x0, x0, 1\n ret\n 1: ret");

FUNCTION(keep_above, "str x0, [sp, 16]\n ldr x0, [sp, 16]\n ret");
FUNCTION(keep, "ret");

FUNCTION(read_above, "ldr x0, [sp, 16]\n ret");
FUNCTION(read_above_again, "add x9, sp, 32\n ldr x0, [x9, -16]\n ret");

FUNCTION(find_zero, "1: ldr w1, [x0]\n cbz w1, 2f\n add x0, x0, 4\n b 1b\n 2: ret");
FUNCTION(find_zero_by_index,
         "mov x1, xzr\n 1: ldr w2, [x0, x1, lsl 2]\n add x1, x1, 1\n cbnz w2, 1b\n"
         "add x0, x0, x1, lsl 2\n sub x0, x0, 4\n ret");
FUNCTION(find_zero_late, "1: ldr w1, [x0, 4]!\n cbnz w1, 1b\n ret");

FUNCTION(fill_by_index,
         "mov w3, 1\n mov x2, xzr\n cbz w1, 2f\n"
         "1: strb w3, [x0, x2]\n add w2, w2, 1\n cmp w2, w1\n b.ne 1b\n"
         "2: ret");
FUNCTION(fill_by_pointer,
         "mov w3, 1\n cbz w1, 2f\n add x2, x0, w1, uxtw\n"
         "1: strb w3, [x0], 1\n cmp x0, x2\n b.ne 1b\n"
         "2: ret");
FUNCTION(fill_unless_large,
         "mov w3, 1\n mov w4, 0x7fffffff\n cmp x1, x4\n b.hi 2f\n cbz w1, 2f\n"
         "1: strb w3, [x0], 1\n subs w1, w1, 1\n b.ne 1b\n"
         "2: ret");

#endif
