/* Accesses at the edge of what a contract allows (N03). */
#include <stdint.h>

#define SETTLE(v) __asm__ volatile("" : "+r"(v) : : "memory")

/* It looks before it checks. The value is dropped if the index was too large, but the load has happened. */
uint32_t peek_then_check(const uint32_t *p, uint32_t n, uint32_t i) {
    uint32_t v = p[i];
    SETTLE(v);
    return i < n ? v : 0;
}

uint32_t check_then_peek(const uint32_t *p, uint32_t n, uint32_t i) {
    if (i >= n)
        return 0;
    uint32_t v = p[i];
    SETTLE(v);
    return v;
}

/* A wrong index ends the program, but only after the load. */
uint32_t peek_then_trap(const uint32_t *p, uint32_t n, uint32_t i) {
    uint32_t v = p[i];
    SETTLE(v);
    if (i >= n)
        __builtin_trap();
    return v;
}

/* Two ways to notice the end of an array. They agree because no array wraps around the end of memory. */
void clear_below(uint32_t *p, uint32_t n) {
    uintptr_t end = (uintptr_t)p + 4 * (uintptr_t)n;
    for (uintptr_t q = (uintptr_t)p; q < end; q += 4)
        *(uint32_t *)q = 0;
}

void clear_until(uint32_t *p, uint32_t n) {
    uintptr_t end = (uintptr_t)p + 4 * (uintptr_t)n;
    for (uintptr_t q = (uintptr_t)p; q != end; q += 4)
        *(uint32_t *)q = 0;
}

/* Eight bytes in and four bytes out. They may have any part in common. */
uint32_t wide_then_narrow(uint8_t *p, uint32_t i, uint32_t j, uint64_t v) {
    __builtin_memcpy(p + i, &v, sizeof v);
    __asm__ volatile("" : : : "memory");
    uint32_t w;
    __builtin_memcpy(&w, p + j, sizeof w);
    return w;
}

/* The same, one byte at a time, and the last byte first. */
uint32_t byte_by_byte(uint8_t *p, uint32_t i, uint32_t j, uint64_t v) {
#define PUT(k) *(volatile uint8_t *)(p + i + (k)) = (uint8_t)(v >> 8 * (k))
#define GET(k) ((uint32_t) * (volatile uint8_t *)(p + j + (k)) << 8 * (k))
    PUT(7);
    PUT(6);
    PUT(5);
    PUT(4);
    PUT(3);
    PUT(2);
    PUT(1);
    PUT(0);
    uint32_t w = GET(3);
    w |= GET(2);
    w |= GET(1);
    return w | GET(0);
}

uint64_t direct(const uint64_t *p) {
    return *p;
}

#ifdef __x86_64__
/* One instruction loads from the caller's memory and stores on the stack. */
__attribute__((naked)) uint64_t through_the_stack(__attribute__((unused)) const uint64_t *p) {
    __asm__("pushq (%rdi)\n\tpopq %rax\n\tretq");
}
#endif
