/* The memory milestone (M1): one 64-bit read, invert and write against two
 * 32-bit ones, at an arbitrary address. No loops, so only the memory model is
 * on trial.
 */
#include <stdint.h>

void step_2x32(uint32_t *p) {
    p[0] = ~p[0];
    __asm__ volatile("" : : : "memory"); /* keep the two steps separate */
    p[1] = ~p[1];
}

void step_1x64(uint32_t *p) {
    uint64_t v;
    __builtin_memcpy(&v, p, sizeof v);
    v = ~v;
    __builtin_memcpy(p, &v, sizeof v);
}

void step_1x64_low_half(uint32_t *p) {
    uint64_t v;
    __builtin_memcpy(&v, p, sizeof v);
    __asm__("" : "+r"(v)); /* keep the store 64 bits wide */
    v ^= UINT64_C(0x00000000ffffffff);
    __builtin_memcpy(p, &v, sizeof v);
}
