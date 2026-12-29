/* Small functions whose equality rests on a promise about the whole run.
 *
 * The original has two such promises. With --bound it looks only at runs that enter each block a few
 * times, and with --verify_nacl every index register is a small number at each access to memory.
 * tests/test_promises.py says which promise makes which two functions equal.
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

/* The sum of the numbers below N, up and down. */
FUNCTION(sum_down,
         "xorl %eax, %eax\n testq %rdi, %rdi\n je 2f\n"
         "1: subq $1, %rdi\n addq %rdi, %rax\n testq %rdi, %rdi\n jne 1b\n"
         "2: ret");
FUNCTION(sum_down_again,
         "xorl %edx, %edx\n movq %rdi, %rcx\n testq %rcx, %rcx\n je 2f\n"
         "1: leaq -1(%rdx, %rcx), %rdx\n decq %rcx\n jne 1b\n"
         "2: movq %rdx, %rax\n ret");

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
