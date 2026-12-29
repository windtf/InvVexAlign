/* One loop with a branch, with the branch the other way round, and without a branch (N07). Every
 * number above the limit becomes the limit. The result is how many there were. */
#include <stdint.h>

uint32_t clamp(uint32_t *a, uint32_t n, uint32_t limit) {
    uint32_t found = 0;
    for (uint64_t i = 0; i < n; i++) {
        if (__builtin_expect(a[i] > limit, 1)) {
            a[i] = limit;
            found++;
        }
    }
    return found;
}

/* The compiler puts the other way first, so it needs the opposite condition for the jump. */
uint32_t clamp_inverted(uint32_t *a, uint32_t n, uint32_t limit) {
    uint32_t found = 0;
    for (uint64_t i = 0; i < n; i++) {
        if (__builtin_expect(a[i] > limit, 0)) {
            a[i] = limit;
            found++;
        }
    }
    return found;
}

static inline uint32_t one(uint32_t *a, uint32_t limit) {
    uint32_t x = *a;
    *a = x > limit ? limit : x;
    return x > limit;
}

/* It writes every number, and the ones that may stay get their old value. */
uint32_t clamp_without_branches(uint32_t *a, uint32_t n, uint32_t limit) {
    uint32_t found = 0;
    for (uint64_t i = 0; i < n; i++) {
        found += one(a + i, limit);
    }
    return found;
}

/* Two numbers in each round, after a single one if their number is odd. */
uint32_t clamp_pairs(uint32_t *a, uint32_t n, uint32_t limit) {
    uint32_t found = 0;
    uint64_t i = n & 1;
    if (i) {
        found = one(a, limit);
    }
    for (; i < n; i += 2) {
        found += one(a + i, limit);
        found += one(a + i + 1, limit);
    }
    return found;
}

/* A mistake: it also counts the numbers that are equal to the limit. The array comes out right. */
uint32_t clamp_counts_equal_ones(uint32_t *a, uint32_t n, uint32_t limit) {
    uint32_t found = 0;
    for (uint64_t i = 0; i < n; i++) {
        if (__builtin_expect(a[i] >= limit, 0)) {
            a[i] = limit;
            found++;
        }
    }
    return found;
}
