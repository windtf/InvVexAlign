/* Functions with a value that the manual of x86-64 leaves to the processor.
 *
 * It says how far an estimate of 1/x may be off, and every kind of processor gives another one. Only for zeros, infinities
 * and NaNs does it say what comes out. And if bsfl or bsrl finds no bit, some older processors clear the upper half of the
 * register, and all others leave it alone. An emulator has to put something there, and so has the lifted code when it runs.
 * What a program makes of such a value says nothing about a processor. AArch64 has nothing of this kind that the tool
 * supports, so there is nothing here for it.
 */

#define FUNCTION(name, body) __asm__(".globl " #name "\n.type " #name ", %function\n" #name ":\n" body "\n.size " #name ", . - " #name)

#ifdef __x86_64__

/* Four numbers at Y from the four numbers at X, all at once or one after the other. */
#define AT_ONCE(name, estimate, first) FUNCTION(name, "movups (%rdi), %xmm0\n " first " " estimate "ps %xmm0, %xmm0\n movups %xmm0, (%rsi)\n ret")
#define ONE(estimate, at) estimate "ss " #at "(%rdi), %xmm0\n movss %xmm0, " #at "(%rsi)\n "
#define ONE_BY_ONE(name, estimate) FUNCTION(name, ONE(estimate, 0) ONE(estimate, 4) ONE(estimate, 8) ONE(estimate, 12) "ret")
/* What goes in has the other sign, or is twice as large. A zero shows the first one. It takes other numbers to show the second. */
#define NEGATE "movl $0x80000000, %eax\n movd %eax, %xmm1\n pshufd $0, %xmm1, %xmm1\n xorps %xmm1, %xmm0\n"
#define DOUBLE "addps %xmm0, %xmm0\n"
/* Whether X is 3 and the estimate has all 24 bits of the number. The processors that we know give about 12, so they say no. */
#define ESTIMATE(estimate) "xorl %eax, %eax\n cmpl $0x40400000, %edi\n jne 1f\n movd %edi, %xmm0\n " estimate "ss %xmm0, %xmm0\n movd %xmm0, %ecx\n "
#define EVERY_BIT(name, estimate, bits) FUNCTION(name, ESTIMATE(estimate) "cmpl $" #bits ", %ecx\n sete %al\n 1: ret")
/* If X is 3, a division by what the estimate is off. With every bit in place, that is a division by zero. */
#define DIVISION(name, estimate, bits) FUNCTION(name, ESTIMATE(estimate) "subl $" #bits ", %ecx\n movl $1, %eax\n xorl %edx, %edx\n divl %ecx\n 1: ret")
#define ESTIMATES(name, estimate, bits)                                                                                                                  \
    AT_ONCE(name##s, estimate, "");                                                                                                                      \
    AT_ONCE(name##s_negated, estimate, NEGATE);                                                                                                          \
    AT_ONCE(name##s_doubled, estimate, DOUBLE);                                                                                                          \
    ONE_BY_ONE(name##s_one_by_one, estimate);                                                                                                            \
    EVERY_BIT(name##_has_every_bit, estimate, bits);                                                                                                     \
    DIVISION(name##_leaves_a_rest, estimate, bits)

ESTIMATES(inverse, "rcp", 0x3eaaaaab);
ESTIMATES(root, "rsqrt", 0x3f13cd3a);
FUNCTION(no, "xorl %eax, %eax\n ret");

/* Where the first or the last bit of X is, in the lower half of a register. If X has none, the usual processors leave the
 * register alone. The emulator and the lifted code set the upper half to zero. */
#define UPPER "movabsq $0x100000000, %rax\n "
#define BIT(name, scan)                                                                                                                                  \
    FUNCTION(name##_bit, UPPER scan " %edi, %eax\n ret");                                                                                                \
    FUNCTION(name##_bit_if_any, UPPER "testl %edi, %edi\n je 1f\n " scan " %edi, %eax\n 1: ret")
BIT(first, "bsfl");
BIT(last, "bsrl");

/* Here something else takes its place if X has no bit: in the same step, in another block, or after a detour through memory. */
FUNCTION(bit_or_32, "bsfl %edi, %eax\n movl $32, %ecx\n cmovel %ecx, %eax\n ret");
FUNCTION(bit_or_33, "bsfl %edi, %eax\n movl $33, %ecx\n cmovel %ecx, %eax\n ret");
FUNCTION(bit_or_33_by_a_jump, "bsfl %edi, %eax\n jne 1f\n movl $33, %eax\n 1: ret");
FUNCTION(bit_or_33_in_memory, "bsfl %edi, %eax\n pushq %rax\n testl %edi, %edi\n jne 1f\n movq $33, (%rsp)\n 1: popq %rax\n ret");

/* And here such a value decides about the result, though that is another number: by a jump, by way of the stack, or as a place in
 * memory. On the usual processors the first two always give 0, and the other two are equal. */
FUNCTION(no_by_a_jump, UPPER "bsfl %edi, %eax\n shrq $32, %rax\n jne 1f\n testl %edi, %edi\n jne 1f\n movl $1, %eax\n ret\n 1: xorl %eax, %eax\n ret");
FUNCTION(no_by_the_stack, UPPER "bsfl %edi, %eax\n pushq %rax\n movl 4(%rsp), %eax\n popq %rcx\n testl %edi, %edi\n setne %cl\n orb %cl, %al\n xorb $1, %al\n"
                                " movzbl %al, %eax\n ret");
FUNCTION(word_by_the_bit, UPPER "bsfl %edi, %eax\n shrq $32, %rax\n movl (%rsi, %rax, 4), %eax\n ret");
FUNCTION(word_by_a_test, "xorl %eax, %eax\n testl %edi, %edi\n sete %al\n movl (%rsi, %rax, 4), %eax\n ret");

#else

FUNCTION(no, "mov w0, #0\n ret");

#endif
