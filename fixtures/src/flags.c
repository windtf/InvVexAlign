/* A loop that begins with a conditional jump. The first time, the flags for it come from another
 * instruction, and of another kind, than in all later rounds. */
#include <stdint.h>

uint32_t sum(const uint32_t *a, uint32_t n) {
    uint32_t total = 0;
    for (uint64_t i = 0; i < n; i++) {
        total += a[i];
    }
    return total;
}

#define FUNCTION(name, text) __attribute__((naked)) void name(void) { __asm__(text); }

#ifdef __x86_64__

FUNCTION(sum_jumps_first,
         "xorl %eax, %eax\n"
         "testl %esi, %esi\n"
         "jmp 2f\n"
         "1: addl (%rdi), %eax\n"
         "leaq 4(%rdi), %rdi\n"
         "subl $1, %esi\n"
         "2: jne 1b\n"
         "ret")

#else

FUNCTION(sum_jumps_first,
         "mov w8, #0\n"
         "tst w1, w1\n"
         "b 2f\n"
         "1: ldr w9, [x0], #4\n"
         "add w8, w8, w9\n"
         "subs w1, w1, #1\n"
         "2: b.ne 1b\n"
         "mov w0, w8\n"
         "ret")

#endif
