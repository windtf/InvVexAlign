/* Pointers that wait in the stack frame, and registers that belong to the caller (N06, 6.1). */
#include <stdint.h>

#define SETTLE(v) __asm__ volatile("" : "+r"(v))

uint64_t twice(uint64_t x) {
    return x + x;
}

/* Without any optimisation: the arguments go to the frame, and every use of them loads them again. */
__attribute__((optnone)) void add_up_in_the_frame(uint32_t *total, const uint32_t *p, uint32_t n) {
    *total = 0;
    for (uint32_t i = 0; i < n; i++)
        *total += p[i];
}

/* The compiler is not told what these lines do to a register that the caller relies on, or does not. */
#ifdef __x86_64__
#define LOSE_A_REGISTER() __asm__ volatile("xorl %ebx, %ebx")
#define USE_ANOTHER_ONE() __asm__ volatile("pxor %xmm8, %xmm8")
#else
#define LOSE_A_REGISTER() __asm__ volatile("mov x19, xzr")
#define USE_ANOTHER_ONE() __asm__ volatile("mov v8.d[1], xzr") /* only the lower half of v8 has to survive */

uint64_t twice_without_d8(uint64_t x) {
    __asm__ volatile("movi v8.2d, #0");
    return x + x;
}
#endif

uint64_t twice_and_a_lost_register(uint64_t x) {
    LOSE_A_REGISTER();
    return x + x;
}

uint64_t twice_with_another_register(uint64_t x) {
    USE_ANOTHER_ONE();
    return x + x;
}

/* It keeps the register by way of the stack. */
uint64_t twice_and_a_saved_register(uint64_t x) {
#ifdef __x86_64__
    register uint64_t kept __asm__("rbx") = x;
#else
    register uint64_t kept __asm__("x19") = x;
#endif
    SETTLE(kept);
    return kept + kept;
}
