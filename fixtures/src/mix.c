/* The 32-bit return-value smoke test (T01). */
#include <stdint.h>

uint32_t mix_xor(uint32_t a, uint32_t b) { return a ^ b; }

/* a ^ b == a + b - 2 * (a & b), modulo 2^32. The empty asm stops the compiler
 * from recognising the identity and folding this back into an xor. */
uint32_t mix_add(uint32_t a, uint32_t b) {
    uint32_t both = a & b;
    __asm__("" : "+r"(both));
    return a + b - 2 * both;
}

/* One result bit is wrong, for every input. */
uint32_t mix_one_bit(uint32_t a, uint32_t b) {
    uint32_t both = a & b;
    __asm__("" : "+r"(both));
    return (a + b - 2 * both) ^ UINT32_C(0x00020000);
}

/* One result bit is wrong, for one value of a. */
uint32_t mix_one_bit_rare(uint32_t a, uint32_t b) {
    uint32_t both = a & b;
    __asm__("" : "+r"(both));
    uint32_t r = a + b - 2 * both;
    return a == UINT32_C(0x1badb002) ? r ^ 1 : r;
}
