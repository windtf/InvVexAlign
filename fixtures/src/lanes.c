// The same work on one word at a time and on four at a time, for x86-64 and AArch64.
//
// The versions for four words use the vector instructions of their processor, and end with a loop
// for the words that are left over. The ones called wrong have a mistake in a single lane, so it
// takes a full group of four to see it.

#include <stdint.h>

#ifdef __x86_64__
#include <immintrin.h>
// 32-bit products in four lanes came after the baseline of x86-64.
#define WITH_PRODUCTS __attribute__((target("sse4.1")))
typedef __m128i four;
static inline four load(const uint32_t *at) { return _mm_loadu_si128((const four *)at); }
static inline void store(uint32_t *at, four x) { _mm_storeu_si128((four *)at, x); }
static inline four words(uint32_t a, uint32_t b, uint32_t c, uint32_t d) { return _mm_setr_epi32((int)a, (int)b, (int)c, (int)d); }
static inline four sums(four x, four y) { return _mm_add_epi32(x, y); }
static inline four differences(four x, four y) { return _mm_xor_si128(x, y); }
WITH_PRODUCTS static inline four products(four x, four y) { return _mm_mullo_epi32(x, y); }
static inline uint32_t total(four x) {
    x = _mm_add_epi32(x, _mm_srli_si128(x, 8));
    return (uint32_t)_mm_cvtsi128_si32(_mm_add_epi32(x, _mm_srli_si128(x, 4)));
}
#else
#include <arm_neon.h>
#define WITH_PRODUCTS
typedef uint32x4_t four;
static inline four load(const uint32_t *at) { return vld1q_u32(at); }
static inline void store(uint32_t *at, four x) { vst1q_u32(at, x); }
static inline four words(uint32_t a, uint32_t b, uint32_t c, uint32_t d) { return (four){a, b, c, d}; }
static inline four sums(four x, four y) { return vaddq_u32(x, y); }
static inline four differences(four x, four y) { return veorq_u32(x, y); }
static inline four products(four x, four y) { return vmulq_u32(x, y); }
static inline uint32_t total(four x) { return vaddvq_u32(x); }
#endif

// to[i] = (from[i] + key) ^ from[i], for every i below n.

void mix_words(uint32_t *to, const uint32_t *from, uint64_t n, uint32_t key) {
    for (uint64_t i = 0; i < n; i++)
        to[i] = (from[i] + key) ^ from[i];
}

static inline __attribute__((always_inline)) void mix(uint32_t *to, const uint32_t *from, uint64_t n, uint32_t key, four keys) {
    uint64_t i = 0;
    for (; n - i >= 4; i += 4) {
        four x = load(from + i);
        store(to + i, differences(sums(x, keys), x));
    }
    for (; i < n; i++)
        to[i] = (from[i] + key) ^ from[i];
}

void mix_lanes(uint32_t *to, const uint32_t *from, uint64_t n, uint32_t key) {
    mix(to, from, n, key, words(key, key, key, key));
}

void mix_lanes_wrong(uint32_t *to, const uint32_t *from, uint64_t n, uint32_t key) {
    mix(to, from, n, key, words(key, key, key + 1, key));
}

// The sum of a[i] * b[i], for every i below n.

uint32_t dot_words(const uint32_t *a, const uint32_t *b, uint64_t n) {
    uint32_t sum = 0;
    for (uint64_t i = 0; i < n; i++)
        sum += a[i] * b[i];
    return sum;
}

WITH_PRODUCTS uint32_t dot_lanes(const uint32_t *a, const uint32_t *b, uint64_t n) {
    uint64_t i = 0;
    four each = words(0, 0, 0, 0);
    for (; n - i >= 4; i += 4)
        each = sums(each, products(load(a + i), load(b + i)));
    uint32_t sum = total(each);
    for (; i < n; i++)
        sum += a[i] * b[i];
    return sum;
}

WITH_PRODUCTS uint32_t dot_lanes_wrong(const uint32_t *a, const uint32_t *b, uint64_t n) {
    uint64_t i = 0;
    four each = words(0, 0, 0, 0), one = words(0, 1, 0, 0);
    for (; n - i >= 4; i += 4)
        each = sums(each, products(load(a + i), differences(load(b + i), one)));
    uint32_t sum = total(each);
    for (; i < n; i++)
        sum += a[i] * b[i];
    return sum;
}
