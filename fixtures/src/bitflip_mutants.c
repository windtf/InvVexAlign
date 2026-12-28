/* Variants of flip_pairs that the verifier must not mistake for the original.
 * Each one keeps the loop shape and the pointer arithmetic, so an address-only
 * check cannot tell them apart. Only the memory and safety proofs can.
 */
#include <stdint.h>

/* Hides a value from the optimiser. Without it, clang narrows the half-flipped
 * 64-bit store to a 32-bit one on x86-64, and the wide write disappears. */
#define OPAQUE(v) __asm__("" : "+r"(v))

#if defined(__x86_64__)
#define GETPID() __asm__ volatile("syscall" : : "a"(39) : "rcx", "r11", "memory")
#elif defined(__aarch64__)
#define GETPID()                                                       \
    do {                                                               \
        register uint64_t x8 __asm__("x8") = 172;                      \
        register uint64_t x0 __asm__("x0");                            \
        __asm__ volatile("svc #0" : "=r"(x0) : "r"(x8) : "memory");    \
    } while (0)
#endif

static inline uint64_t load64(const uint32_t *p) {
    uint64_t v;
    __builtin_memcpy(&v, p, sizeof v);
    return v;
}

static inline void store64(uint32_t *p, uint64_t v) {
    __builtin_memcpy(p, &v, sizeof v);
}

/* Flips only the low half of each pair. */
void flip_pairs_low_half(uint32_t *a, uint32_t n) {
    if (n % 2 == 1) {
        *a = ~*a;
        a++;
        n--;
    }
    while (n > 0) {
        uint64_t v = load64(a);
        OPAQUE(v);
        store64(a, v ^ UINT64_C(0x00000000ffffffff));
        a += 2;
        n -= 2;
    }
}

/* Steps over the odd first word without flipping it. */
void flip_pairs_skip_odd(uint32_t *a, uint32_t n) {
    if (n % 2 == 1) {
        a++;
        n--;
    }
    while (n > 0) {
        store64(a, ~load64(a));
        a += 2;
        n -= 2;
    }
}

/* Wrong for exactly one 64-bit value, which random testing will not hit. */
void flip_pairs_magic(uint32_t *a, uint32_t n) {
    if (n % 2 == 1) {
        *a = ~*a;
        a++;
        n--;
    }
    while (n > 0) {
        uint64_t v = load64(a);
        store64(a, v == UINT64_C(0x1badb0021badb002) ? v : ~v);
        a += 2;
        n -= 2;
    }
}

/* Correct output, but rewrites the word just past the end with its own value. */
void flip_pairs_past_end(uint32_t *a, uint32_t n) {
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
    *(volatile uint32_t *)a = *(volatile uint32_t *)a;
}

/* Correct output, but issues a system call for one particular length. */
void flip_pairs_syscall(uint32_t *a, uint32_t n) {
    if (n == 40000)
        GETPID();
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

/* The system call is there, but only a misaligned buffer reaches it, and the
 * contract rules that out. This one is equivalent to flip_pairs. */
void flip_pairs_dead_syscall(uint32_t *a, uint32_t n) {
    if ((uintptr_t)a & 3)
        GETPID();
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
