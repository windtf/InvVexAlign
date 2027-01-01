/* Small functions that take and leave things where no C compiler would put them.
 *
 * The case files of tests/integration/test_places.py say what is in which register or condition flag. Every
 * function but the ones about a stack frame is a few instructions long and has no memory of its own.
 */

#define FUNCTION(name, body) __asm__(".globl " #name "\n.type " #name ", %function\n" #name ":\n" body "\n.size " #name ", . - " #name)

#ifdef __x86_64__

/* X + Y + carry, with the carry in the carry flag or in a register. */
FUNCTION(add_with_carry, "adcq %rsi, %rdi\n movq %rdi, %rax\n ret");
FUNCTION(add_and_a_bit, "andl $1, %edx\n leaq (%rdi, %rsi), %rax\n addq %rdx, %rax\n ret");
FUNCTION(add_and_a_byte, "movzbl %dl, %eax\n addq %rsi, %rax\n addq %rdi, %rax\n ret");
FUNCTION(add_without_carry, "leaq (%rdi, %rsi), %rax\n ret");

/* Is X below Y, and are they equal? */
FUNCTION(compare, "cmpq %rsi, %rdi\n ret");
FUNCTION(compare_again, "movq %rdi, %rax\n subq %rsi, %rax\n ret");
FUNCTION(compare_other_way, "cmpq %rdi, %rsi\n ret");
FUNCTION(compare_in_registers, "xorl %eax, %eax\n xorl %ecx, %ecx\n cmpq %rsi, %rdi\n setb %al\n sete %ah\n ret");

/* A shift by a number that may be zero leaves the flags alone then. */
FUNCTION(shift_and_carry, "movl %esi, %ecx\n shll %cl, %edi\n ret");

/* The two halves of a 16-bit register. */
FUNCTION(swap_halves, "xchgb %ah, %al\n ret");
FUNCTION(rotate_halves, "rolw $8, %ax\n ret");
FUNCTION(copy_a_half, "movb %ah, %al\n ret");
FUNCTION(nothing, "ret");

/* A result where the calling convention wants the caller's own value. */
FUNCTION(twice_in_rbx, "leaq (%rdi, %rdi), %rbx\n ret");
FUNCTION(twice_in_rax, "movq %rdi, %rax\n shlq $1, %rax\n ret");
FUNCTION(twice_and_a_lost_register, "leaq (%rdi, %rdi), %rax\n xorl %ebx, %ebx\n ret");

/* Vectors as numbers of 128 and 256 bits. */
FUNCTION(add_lanes, "paddd %xmm1, %xmm0\n ret");
FUNCTION(add_lanes_again, "movdqa %xmm1, %xmm2\n paddd %xmm0, %xmm2\n movdqa %xmm2, %xmm0\n ret");
FUNCTION(add_long_lanes, "paddq %xmm1, %xmm0\n ret");
FUNCTION(add_wide_lanes, "vpaddd %ymm1, %ymm0, %ymm0\n ret");
FUNCTION(add_wide_lanes_again, "vpaddd %ymm0, %ymm1, %ymm0\n ret");
FUNCTION(add_half_the_lanes, "vpaddd %xmm1, %xmm0, %xmm0\n ret");

/* A floating-point number, alone and after something that changes few numbers or none. */
FUNCTION(number, "movq %xmm0, %rax\n ret");
FUNCTION(number_plus_zero, "xorpd %xmm1, %xmm1\n addsd %xmm1, %xmm0\n movq %xmm0, %rax\n ret");
FUNCTION(number_minus_zero, "xorpd %xmm1, %xmm1\n subsd %xmm1, %xmm0\n movq %xmm0, %rax\n ret");
FUNCTION(number_times_one, "movabsq $0x3ff0000000000000, %rax\n movq %rax, %xmm1\n mulsd %xmm1, %xmm0\n movq %xmm0, %rax\n ret");
FUNCTION(number_plus_number, "addsd %xmm0, %xmm0\n movq %xmm0, %rax\n ret");
FUNCTION(number_times_two, "movabsq $0x4000000000000000, %rax\n movq %rax, %xmm1\n mulsd %xmm1, %xmm0\n movq %xmm0, %rax\n ret");

/* What is above the return address, and what is below it. */
FUNCTION(load_from_the_caller, "movq 8(%rsp), %rax\n ret");
FUNCTION(load_by_another_register, "movq %rsp, %rcx\n movq 8(%rcx), %rax\n ret");
FUNCTION(load_further_up, "movq 16(%rsp), %rax\n ret");
FUNCTION(leave_a_word_below, "movq %rdi, -16(%rsp)\n movq %rdi, %rax\n ret");
FUNCTION(leave_nothing_below, "movq %rdi, %rax\n ret");
FUNCTION(store_and_load, "leaq -16(%rsp), %rcx\n movq %rdi, (%rcx)\n movq -16(%rsp), %rax\n ret");

/* A function that knows what memory holds. */
FUNCTION(load_a_word, "movl (%rdi), %eax\n ret");
FUNCTION(just_five, "movl $5, %eax\n ret");
FUNCTION(just_six, "movl $6, %eax\n ret");

/* A function that leaves a note in memory. */
FUNCTION(double_with_a_note, "leaq (%rsi, %rsi), %rax\n movq %rax, (%rdi)\n ret");
FUNCTION(double_without_a_note, "leaq (, %rsi, 2), %rax\n ret");

/* A word at an address that the code itself has. */
FUNCTION(load_global, "movq 0x601080, %rax\n ret");
FUNCTION(load_global_by_pointer, "movl $0x601080, %ecx\n movq (%rcx), %rax\n ret");
FUNCTION(load_the_next_global, "movq 0x601088, %rax\n ret");
FUNCTION(store_global, "movq %rdi, 0x601080\n ret");
FUNCTION(store_global_in_halves, "movl %edi, 0x601080\n shrq $32, %rdi\n movl %edi, 0x601084\n ret");
FUNCTION(store_half_a_global, "movl %edi, 0x601080\n ret");

/* The same with an address that is relative to a segment, which starts anywhere. */
FUNCTION(load_by_fs, "movq %fs:(%rdi), %rax\n ret");
FUNCTION(load_by_fs_in_halves, "movl %fs:(%rdi), %eax\n movl %fs:4(%rdi), %edx\n shlq $32, %rdx\n orq %rdx, %rax\n ret");
FUNCTION(load_by_gs, "movq %gs:(%rdi), %rax\n ret");
FUNCTION(load_by_no_segment, "movq (%rdi), %rax\n ret");
FUNCTION(store_by_gs, "movq %rsi, %gs:16(%rdi)\n ret");
FUNCTION(store_by_gs_in_halves, "movl %esi, %gs:16(%rdi)\n shrq $32, %rsi\n addq $4, %rdi\n movl %esi, %gs:16(%rdi)\n ret");
FUNCTION(store_by_fs, "movq %rsi, %fs:16(%rdi)\n ret");

/* A byte as the result. In rbx, the caller wants all the other bits back. The last one leaves the right byte and spoils the rest. */
FUNCTION(a_byte_in_rax, "movl %edi, %eax\n ret");
FUNCTION(a_byte_in_rbx, "movb %dil, %bl\n ret");
FUNCTION(a_byte_and_zeros_in_rbx, "movzbl %dil, %ebx\n ret");

#else

FUNCTION(load_global, "mov x1, #0x1080\n movk x1, #0x60, lsl #16\n ldr x0, [x1]\n ret");

FUNCTION(add_with_carry, "adc x0, x0, x1\n ret");
FUNCTION(add_and_a_bit, "and x2, x2, #1\n add x0, x0, x1\n add x0, x0, x2\n ret");
FUNCTION(add_without_carry, "add x0, x0, x1\n ret");

FUNCTION(compare, "cmp x0, x1\n ret");
FUNCTION(compare_again, "subs x2, x0, x1\n ret");
FUNCTION(compare_other_way, "cmp x1, x0\n ret");

FUNCTION(add_lanes, "add v0.4s, v0.4s, v1.4s\n ret");
FUNCTION(add_long_lanes, "add v0.2d, v0.2d, v1.2d\n ret");

FUNCTION(load_from_the_caller, "ldr x0, [sp, #8]\n ret");
FUNCTION(leave_a_word_below, "str x0, [sp, #-16]\n ret");
FUNCTION(leave_nothing_below, "ret");
FUNCTION(nothing, "ret");

/* A word as the result. The caller wants back all of x19 and the low half of v8, but for the bits of the result. */
FUNCTION(a_word_in_x19, "bfi x19, x0, #0, #32\n ret");
FUNCTION(a_word_and_zeros_in_x19, "mov w19, w0\n ret");
FUNCTION(a_word_in_v8, "mov v8.s[0], w0\n ret");
FUNCTION(a_word_and_zeros_in_v8, "fmov s8, w0\n ret");

#endif
