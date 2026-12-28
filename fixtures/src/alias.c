/* Stores and loads whose addresses are symbolic (T04 and T05). */
#include <stdint.h>

static inline uint32_t load32(const uint8_t *p) {
    uint32_t v;
    __builtin_memcpy(&v, p, sizeof v);
    return v;
}

static inline void store32(uint8_t *p, uint32_t v) {
    __builtin_memcpy(p, &v, sizeof v);
}

/* A load after a store. i and j may be equal, disjoint or overlapping. */
uint32_t store_then_load(uint8_t *p, uint32_t i, uint32_t j, uint32_t v) {
    store32(p + i, v);
    __asm__ volatile("" : : : "memory");
    return load32(p + j);
}

/* A store that happens on one branch only. */
uint32_t store_if(uint8_t *p, uint32_t i, uint32_t j, uint32_t v) {
    if (v & 1)
        store32(p + i, v);
    __asm__ volatile("" : : : "memory");
    return load32(p + j);
}

/* One store with exactly 256 possible destinations. */
void poke_256(uint8_t *p, uint32_t x) {
    uint32_t k = x & 0xff;
    p[k] = (uint8_t)~p[k];
}

/* One store with exactly 257 possible destinations: 0 to 256. */
void poke_257(uint8_t *p, uint32_t x) {
    uint32_t k = (x & 0xff) + ((x >> 8) & 1);
    p[k] = (uint8_t)~p[k];
}

/* The same 257 destinations, computed another way. */
void poke_257_alt(uint8_t *p, uint32_t x) {
    uint8_t *q = p + ((x >> 8) & 1);
    __asm__("" : "+r"(q));
    q += x & 0xff;
    *q ^= 0xff;
}
