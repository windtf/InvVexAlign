/* The sum of the words of an array, with an index that counts from its middle.
 *
 * The index is below zero in the first half and above it in the second one, so what these loops know about it is about
 * signed numbers. The first two functions add up the words, and the second one takes two per round. The third one
 * forgets the last word if their number is odd. Without the empty line of assembly, the compiler would count from zero.
 */
#include <stdint.h>

#define FROM(first) ({ int64_t start = (first); __asm__("" : "+r"(start)); start; })

uint32_t from_the_middle(const uint32_t *a, uint32_t n) {
    int64_t half = n / 2, end = n - half;
    const uint32_t *middle = a + half;
    uint32_t total = 0;
    for (int64_t i = FROM(-half); i < end; i++) {
        total += middle[i];
    }
    return total;
}

uint32_t from_the_middle_by_two(const uint32_t *a, uint32_t n) {
    int64_t half = n / 2, end = n - half;
    const uint32_t *middle = a + half;
    uint32_t total = 0;
    int64_t i = FROM(-half);
    for (; i < end - 1; i += 2) {
        total += middle[i];
        total += middle[i + 1];
    }
    if (i < end) {
        total += middle[i];
    }
    return total;
}

uint32_t from_the_middle_all_pairs(const uint32_t *a, uint32_t n) {
    int64_t half = n / 2, end = n - half;
    const uint32_t *middle = a + half;
    uint32_t total = 0;
    for (int64_t i = FROM(-half); i < end - 1; i += 2) {
        total += middle[i];
        total += middle[i + 1];
    }
    return total;
}
