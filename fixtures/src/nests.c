/* Loops inside loops, and loops one after the other.
 *
 * Each group holds two functions that do the same and one or more that do not.
 * tests/integration/test_nests.py says what they are compared under. Every loop may run zero times.
 */
#include <stdint.h>

#define STEP(sum, item) ((sum) * 3 + (item))

/* Goes over the first M items N times. The inner counter starts again every time. */
uint32_t again_by_index(const uint32_t *items, uint32_t n, uint32_t m) {
    uint32_t sum = 0;
    for (uint32_t i = 0; i < n; i++)
        for (uint32_t j = 0; j < m; j++)
            sum = STEP(sum, items[j]);
    return sum;
}

uint32_t again_by_pointer(const uint32_t *items, uint32_t n, uint32_t m) {
    uint32_t sum = 0;
    for (; n; n--)
        for (const uint32_t *item = items, *end = items + m; item != end; item++)
            sum = STEP(sum, *item);
    return sum;
}

/* The inner counter never starts again, so only the first round does anything. */
uint32_t again_but_once(const uint32_t *items, uint32_t n, uint32_t m) {
    uint32_t sum = 0;
    for (uint32_t i = 0, j = 0; i < n; i++)
        for (; j < m; j++)
            sum = STEP(sum, items[j]);
    return sum;
}

/* With no items to go over, this one gives N. */
uint32_t again_but_empty(const uint32_t *items, uint32_t n, uint32_t m) {
    return m ? again_by_index(items, n, m) : n;
}

/* Fills N items, and then adds them up from the last to the first. One counter goes up, the next one down. */
uint32_t fill_and_sum_by_index(uint32_t *items, uint32_t n, uint32_t first) {
    for (uint32_t i = 0; i < n; i++)
        items[i] = first ^ i;
    uint32_t sum = 0;
    for (uint32_t i = n; i > 0; i--)
        sum = STEP(sum, items[i - 1]);
    return sum;
}

uint32_t fill_and_sum_by_pointer(uint32_t *items, uint32_t n, uint32_t first) {
    uint32_t *item = items;
    for (uint32_t left = n; left; left--)
        *item++ = first ^ (n - left);
    uint32_t sum = 0;
    while (item != items)
        sum = STEP(sum, *--item);
    return sum;
}

/* Leaves out the first item in the second loop. */
uint32_t fill_and_sum_too_little(uint32_t *items, uint32_t n, uint32_t first) {
    uint32_t *item = items;
    for (uint32_t left = n; left; left--)
        *item++ = first ^ (n - left);
    uint32_t sum = 0;
    while (item != items && item != items + 1)
        sum = STEP(sum, *--item);
    return sum;
}

/* N times: turns the sum by M bits, for an M below 4. The first function does it bit by bit in a loop of its own. */
uint32_t turn_by_steps(uint32_t sum, uint32_t n, uint32_t m) {
    for (uint32_t i = 0; i < n; i++) {
        for (uint32_t j = 0; j < (m & 3); j++)
            sum = sum << 1 | sum >> 31;
        sum += i;
    }
    return sum;
}

uint32_t turn_at_once(uint32_t sum, uint32_t n, uint32_t m) {
    for (uint32_t i = 0; i < n; i++)
        sum = (sum << (m & 3) | sum >> (-(m & 3) & 31)) + i;
    return sum;
}

/* Never turns by more than two bits. */
uint32_t turn_too_little(uint32_t sum, uint32_t n, uint32_t m) {
    m = (m & 3) > 2 ? 2 : m & 3;
    for (uint32_t i = 0; i < n; i++)
        sum = (sum << m | sum >> (-m & 31)) + i;
    return sum;
}
