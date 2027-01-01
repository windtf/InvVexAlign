/* A loop with 256 ways through it: for each bit of a byte, one branch.
 *
 * The largest graph in the paper has 254 edges. tests/integration/test_large.py proves these two equal with one that has more.
 */
#include <stdint.h>

/* Something that has to happen where it stands, so no compiler can do without the branch around it. */
#define HERE __asm__ volatile("")

#define EACH_BIT(DO) DO(0, 3) DO(1, 10) DO(2, 31) DO(3, 100) DO(4, 316) DO(5, 1000) DO(6, 3162) DO(7, 10000)
#define ALL (3 + 10 + 31 + 100 + 316 + 1000 + 3162 + 10000)

#define PUT_ON(BIT, WEIGHT) if (x >> BIT & 1) { HERE; sum += WEIGHT; }
#define TAKE_OFF(BIT, WEIGHT) if (!(x >> BIT & 1)) { HERE; sum -= WEIGHT; }

/* Adds the weight of every bit that is set. */
uint32_t weigh(const uint8_t *bytes, uint32_t n) {
    uint32_t sum = 0;
    for (uint32_t i = 0; i < n; i++) {
        uint32_t x = bytes[i];
        EACH_BIT(PUT_ON)
    }
    return sum;
}

/* Adds all weights at once, and then takes off those of the bits that are not set. Every branch is the other way round. */
uint32_t weigh_the_rest(const uint8_t *bytes, uint32_t n) {
    uint32_t sum = 0;
    for (; n; n--) {
        uint32_t x = *bytes++;
        sum += ALL;
        EACH_BIT(TAKE_OFF)
    }
    return sum;
}

/* One of the 256 ways ends with another sum. It has the same branches. */
uint32_t weigh_one_wrong(const uint8_t *bytes, uint32_t n) {
    uint32_t sum = 0;
    for (; n; n--) {
        uint32_t x = *bytes++;
        sum += ALL + (x == 0xB6);
        EACH_BIT(TAKE_OFF)
    }
    return sum;
}
