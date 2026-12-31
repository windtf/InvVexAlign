/* Functions that write over their own code, or over a constant that they read.
 *
 * Each one is about to return 1. Those with "two" in their names write a 2 into that instruction before they get there, and
 * those with "one" write the 1 that is there already. So where a program may change its code, only the latter are equal to
 * "one". The address comes from an instruction of its own. In between there is nothing, or a place that a jump leads to, or
 * the stack, or a loop that writes one byte at a time.
 */

static const int number __attribute__((used)) = 1;

#define FUNCTION(name, body) __asm__(".globl " #name "\n.type " #name ", %function\n" #name ":\n" body "\n.size " #name ", . - " #name)

#ifdef __x86_64__

FUNCTION(one, "movl $1, %eax\n ret");

/* The last four bytes of "movl $1, %eax" are the number. */
#define AT_ONCE(name, n) FUNCTION(name, "leaq 1f(%rip), %rdx\n movl $" #n ", 1(%rdx)\n 1: movl $1, %eax\n ret")
#define AFTER_A_JUMP(name, n) FUNCTION(name, "leaq 1f(%rip), %rdx\n testl %edi, %edi\n je 2f\n nop\n 2: movl $" #n ", 1(%rdx)\n 1: movl $1, %eax\n ret")
#define THROUGH_THE_STACK(name, n) FUNCTION(name, "leaq 1f(%rip), %rdx\n pushq %rdx\n popq %rcx\n movl $" #n ", 1(%rcx)\n 1: movl $1, %eax\n ret")
#define IN_A_LOOP(name, n)                                                                                                                               \
    FUNCTION(name, "leaq 1f(%rip), %rdx\n movl $" #n ", %ecx\n movl $4, %esi\n"                                                                          \
                   " 2: movb %cl, 1(%rdx)\n shrl $8, %ecx\n addq $1, %rdx\n subl $1, %esi\n jne 2b\n 1: movl $1, %eax\n ret")
#define CONSTANT(name, n)                                                                                                                                \
    FUNCTION(name, "leaq number(%rip), %rdx\n testl %edi, %edi\n je 2f\n nop\n 2: movl $" #n ", (%rdx)\n movl number(%rip), %eax\n ret")

#else

FUNCTION(one, "mov w0, #1\n ret");

/* The number is in the bits from 5 to 20 of "mov w0, #1". */
#define NEW(n) " adr x1, 1f\n mov w2, #(" #n " << 5)\n movk w2, #0x5280, lsl #16\n"
#define AT_ONCE(name, n) FUNCTION(name, NEW(n) " str w2, [x1]\n 1: mov w0, #1\n ret")
#define AFTER_A_JUMP(name, n) FUNCTION(name, NEW(n) " cbz w0, 2f\n nop\n 2: str w2, [x1]\n 1: mov w0, #1\n ret")
#define THROUGH_THE_STACK(name, n) FUNCTION(name, NEW(n) " mov x4, sp\n str x1, [x4, #-16]\n ldr x3, [x4, #-16]\n str w2, [x3]\n 1: mov w0, #1\n ret")
#define IN_A_LOOP(name, n)                                                                                                                               \
    FUNCTION(name, NEW(n) " mov w3, #4\n 2: strb w2, [x1], #1\n lsr w2, w2, #8\n subs w3, w3, #1\n b.ne 2b\n 1: mov w0, #1\n ret")
#define CONSTANT(name, n)                                                                                                                                \
    FUNCTION(name, "adrp x1, number\n add x1, x1, :lo12:number\n mov w2, #" #n "\n cbz w0, 2f\n nop\n"                                                   \
                   " 2: str w2, [x1]\n adrp x3, number\n ldr w0, [x3, :lo12:number]\n ret")

#endif

AT_ONCE(one_at_once, 1);
AT_ONCE(two_at_once, 2);
AFTER_A_JUMP(one_after_a_jump, 1);
AFTER_A_JUMP(two_after_a_jump, 2);
THROUGH_THE_STACK(one_through_the_stack, 1);
THROUGH_THE_STACK(two_through_the_stack, 2);
IN_A_LOOP(one_in_a_loop, 1);
IN_A_LOOP(two_in_a_loop, 2);
CONSTANT(one_as_a_constant, 1);
CONSTANT(two_as_a_constant, 2);
