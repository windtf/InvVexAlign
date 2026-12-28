/* The example from section 2 of the brief: flip every bit of n 32-bit words.
 *
 * flip_words handles one word per iteration. flip_pairs handles an odd first
 * word if there is one, then two words per iteration with a single 64-bit
 * operation. Both are well-defined C: the wide access goes through a
 * constant-size memcpy, which the compiler lowers to one load and one store.
 */
#include <stdint.h>

static inline uint64_t load64(const uint32_t *p) {
    uint64_t v;
    __builtin_memcpy(&v, p, sizeof v);
    return v;
}

static inline void store64(uint32_t *p, uint64_t v) {
    __builtin_memcpy(p, &v, sizeof v);
}

void flip_words(uint32_t *a, uint32_t n) {
    for (uint32_t i = 0; i < n; i++)
        a[i] = ~a[i];
}

void flip_pairs(uint32_t *a, uint32_t n) {
    if (n % 2 == 1) {
        *a = ~*a;
        a++;
        n--;
    }
    while (n > 0) {
        store64(a, ~load64(a));
        a += 2;
        n -= 2;
    }
}
