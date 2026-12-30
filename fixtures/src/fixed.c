/* Variables and constants on one page, at addresses that fixed.ld chooses (N03). */
#include <stdint.h>

#define IN(name) __attribute__((section(name), aligned(4)))
#define SETTLE() __asm__ volatile("" : : : "memory")

/* The file has other values for them than a caller may find there. */
IN(".before") uint32_t before[4] = {9, 9, 9, 9};
IN(".ones") const volatile uint32_t ones[4] = {1, 1, 1, 1};
IN(".after") uint32_t after[4] = {0, 0, 0, 0};
IN(".last") uint32_t last[4] = {0, 0, 0, 0};

void add_ones(void) {
    for (uint32_t i = 0; i < 4; i++)
        after[i] = before[i] + ones[i];
}

void add_one(void) {
    for (uint32_t i = 0; i < 4; i++)
        after[i] = before[i] + 1;
}

/* What the file has for two variables and a constant, as numbers. */
uint32_t load_nine(void) { return before[0]; }
uint32_t just_nine(void) { return 9; }
uint32_t load_zero(void) { return after[0]; }
uint32_t just_zero(void) { return 0; }
uint32_t load_one(void) { return ones[0]; }
uint32_t just_one(void) { return 1; }

/* Eight bytes from before[i] on. For i = 3 the upper half would be a constant. */
void store_pair(uint32_t i, uint64_t v) {
    __builtin_memcpy(&before[i], &v, sizeof v);
}

void store_halves(uint32_t i, uint64_t v) {
    before[i] = (uint32_t)v;
    SETTLE();
    before[i + 1] = (uint32_t)(v >> 32);
}

/* The same from after[i] on. For i = 3 the upper half is the first word of the next array. */
void store_pair_later(uint32_t i, uint64_t v) {
    __builtin_memcpy(&after[i], &v, sizeof v);
}

void store_halves_later(uint32_t i, uint64_t v) {
    after[i] = (uint32_t)v;
    SETTLE();
    after[i + 1] = (uint32_t)(v >> 32);
}

/* Below, a sum goes to a variable, and the constants decide what each word counts (N06). */
#define ROUND(i) (before[(i) & 3] ^ ones[(i) & 3])

/* The variable has the sum so far after every round. */
void sum_in_place(uint32_t n) {
    for (uint32_t i = 0; i < n; i++)
        *(volatile uint32_t *)last += ROUND(i);
}

/* It gets the sum at the end. */
void sum_later(uint32_t n) {
    uint32_t sum = last[0];
    for (uint32_t i = 0; i < n; i++)
        sum += ROUND(i);
    last[0] = sum;
}

/* The same without any optimisation: every variable has a place in the frame, and each use loads it again. */
__attribute__((optnone)) void sum_in_the_frame(uint32_t n) {
    uint32_t *to = last;
    uint32_t sum = *to;
    for (uint32_t i = 0; i < n; i++)
        sum += ROUND(i);
    *to = sum;
}

/* The last store is not there if there were four rounds or more. */
void sum_lost(uint32_t n) {
    uint32_t sum = last[0];
    for (uint32_t i = 0; i < n; i++)
        sum += ROUND(i);
    if (n < 4)
        last[0] = sum;
}
