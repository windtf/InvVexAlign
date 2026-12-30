/* Several arrays that may overlap in any way (N02), and a total that is kept in memory or in a register (N06). */
#include <stdint.h>

/* Each array takes over the words of the next one, and the last one those of the first.
   Loads and stores take turns, so the result for overlapping arrays depends on their order. */
void rotate5(uint32_t *a, uint32_t *b, uint32_t *c, uint32_t *d, uint32_t *e, uint32_t n) {
    for (uint32_t i = 0; i < n; i++) {
        uint32_t first = a[i];
        a[i] = b[i];
        b[i] = c[i];
        c[i] = d[i];
        d[i] = e[i];
        e[i] = first;
    }
}

/* The same accesses in the same order, from the last index to the first of a counter that runs down. */
void rotate5_counting_down(uint32_t *a, uint32_t *b, uint32_t *c, uint32_t *d, uint32_t *e, uint32_t n) {
    for (uint32_t left = n; left != 0; left--) {
        uint32_t i = n - left;
        uint32_t first = a[i];
        a[i] = b[i];
        b[i] = c[i];
        c[i] = d[i];
        d[i] = e[i];
        e[i] = first;
    }
}

/* All loads come first. That is the same only if the arrays are apart. */
void rotate5_loads_first(uint32_t *a, uint32_t *b, uint32_t *c, uint32_t *d, uint32_t *e, uint32_t n) {
    for (uint32_t i = 0; i < n; i++) {
        uint32_t v = a[i], w = b[i], x = c[i], y = d[i], z = e[i];
        a[i] = w;
        b[i] = x;
        c[i] = y;
        d[i] = z;
        e[i] = v;
    }
}

/* One of the five arrays keeps its old words. */
void rotate5_without_d(uint32_t *a, uint32_t *b, uint32_t *c, uint32_t *d, uint32_t *e, uint32_t n) {
    for (uint32_t i = 0; i < n; i++) {
        uint32_t first = a[i];
        a[i] = b[i];
        b[i] = c[i];
        c[i] = d[i];
        e[i] = first;
    }
}

/* The total is in memory after every step. */
void add_up(uint32_t *total, const uint32_t *p, uint32_t n) {
    *total = 0;
    for (uint32_t i = 0; i < n; i++)
        *total += p[i];
}

/* The total is in a register and gets to memory at the end. */
void add_up_late(uint32_t *total, const uint32_t *p, uint32_t n) {
    uint32_t sum = 0;
    *total = 0;
    for (uint32_t i = 0; i < n; i++)
        sum += p[i];
    *total = sum;
}

/* It gets there unless the last word was zero. */
void add_up_lost(uint32_t *total, const uint32_t *p, uint32_t n) {
    uint32_t sum = 0, last = 1;
    *total = 0;
    for (uint32_t i = 0; i < n; i++) {
        last = p[i];
        sum += last;
    }
    if (last != 0)
        *total = sum;
}
