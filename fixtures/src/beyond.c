#include <stdint.h>

uint64_t clz64_lzcnt(uint64_t x) {
#if defined(__x86_64__)
    uint64_t out;
    __asm__("lzcntq %1, %0" : "=r"(out) : "r"(x));
    return out;
#else
    return x ? (uint64_t)__builtin_clzll(x) : 64;
#endif
}

static inline uint64_t leading_zeros(uint64_t x) {
    uint64_t count = (x <= UINT32_MAX) * 32;
    x <<= count;
    uint64_t shift = (x >> 48 == 0) * 16;
    x <<= shift;
    count += shift;
    shift = (x >> 56 == 0) * 8;
    x <<= shift;
    count += shift;
    shift = (x >> 60 == 0) * 4;
    x <<= shift;
    count += shift;
    shift = (x >> 62 == 0) * 2;
    x <<= shift;
    return count + shift + (x >> 63 == 0) + (x == 0);
}

uint64_t clz64_scalar(uint64_t x) {
    return leading_zeros(x);
}

uint64_t clz64_wrong(uint64_t x) {
    return leading_zeros(x) - (x == 0);
}
