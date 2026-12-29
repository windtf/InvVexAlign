/* Loads and stores that leave no trace in what a function returns.
 *
 * Each function returns the word at P, and P has only these four bytes. Some of them also touch the word after it.
 * No caller can tell from the result or from memory. Only a list of all loads and stores shows it.
 */

#define FUNCTION(name, body) __asm__(".globl " #name "\n.type " #name ", %function\n" #name ":\n" body "\n.size " #name ", . - " #name)

#ifdef __x86_64__

FUNCTION(one_word, "movl (%rdi), %eax\n ret");
FUNCTION(reads_beyond, "movl (%rdi), %eax\n movl 4(%rdi), %ecx\n ret");
FUNCTION(writes_and_restores, "movl (%rdi), %eax\n movl 4(%rdi), %ecx\n movl $0, 4(%rdi)\n movl %ecx, 4(%rdi)\n ret");
FUNCTION(loads_twice_as_much, "movq (%rdi), %rax\n ret");
/* And this one returns another number. */
FUNCTION(the_next_number, "movl (%rdi), %eax\n addl $1, %eax\n ret");

#else

FUNCTION(one_word, "ldr w0, [x0]\n ret");
FUNCTION(reads_beyond, "ldr w1, [x0, #4]\n ldr w0, [x0]\n ret");
FUNCTION(writes_and_restores, "ldr w1, [x0, #4]\n str wzr, [x0, #4]\n str w1, [x0, #4]\n ldr w0, [x0]\n ret");
FUNCTION(loads_twice_as_much, "ldr x0, [x0]\n ret");
FUNCTION(the_next_number, "ldr w0, [x0]\n add w0, w0, #1\n ret");

#endif
