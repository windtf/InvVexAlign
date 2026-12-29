/* Two functions that differ in the order of a load and a store. If q is b + 1, the first loads
 * the 0 that it has just stored, and the second the byte that was there before. Afterwards the
 * memory is the same. They come from the review of the first four pull requests (R2). */
#include <stdint.h>

uint64_t store_then_load(volatile uint8_t *b, volatile uint8_t *q) {
    b[1] = 0;
    return *q;
}

uint64_t load_then_store(volatile uint8_t *b, volatile uint8_t *q) {
    uint64_t before = *q;
    b[1] = 0;
    return before;
}

/* The same as the first. */
uint64_t store_then_load_again(volatile uint8_t *b, volatile uint8_t *q) {
    uint8_t zero = 0;
    __asm__("" : "+r"(zero)); /* keep the zero in a register */
    b[1] = zero;
    return *q;
}
