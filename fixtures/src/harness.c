/* Runs one fixture function on one input, with no libc and no angr.
 *
 * This is the independent side of the concrete tests: the built machine code
 * runs natively, or under qemu-user, and the result is compared with a plain
 * reference implementation. Request on stdin, reply on stdout:
 *
 *   request: struct request, then `length` bytes of memory image
 *   reply:   uint32 return value, then the `length` bytes afterwards
 *
 * `offset` is where the function's pointer argument lands inside the image, so
 * the caller chooses the alignment and the guard bytes on either side.
 */
#include <stdint.h>

void flip_words(uint32_t *, uint32_t);
void flip_pairs(uint32_t *, uint32_t);
void flip_pairs_low_half(uint32_t *, uint32_t);
void flip_pairs_skip_odd(uint32_t *, uint32_t);
void flip_pairs_magic(uint32_t *, uint32_t);
void flip_pairs_past_end(uint32_t *, uint32_t);
void flip_pairs_syscall(uint32_t *, uint32_t);
void flip_pairs_dead_syscall(uint32_t *, uint32_t);
uint32_t mix_xor(uint32_t, uint32_t);
uint32_t mix_add(uint32_t, uint32_t);
uint32_t mix_one_bit(uint32_t, uint32_t);
uint32_t mix_one_bit_rare(uint32_t, uint32_t);

static void (*const buffer_functions[])(uint32_t *, uint32_t) = {
    flip_words,          flip_pairs,         flip_pairs_low_half,
    flip_pairs_skip_odd, flip_pairs_magic,   flip_pairs_past_end,
    flip_pairs_syscall,  flip_pairs_dead_syscall,
};
static uint32_t (*const value_functions[])(uint32_t, uint32_t) = {
    mix_xor, mix_add, mix_one_bit, mix_one_bit_rare,
};

struct request {
    uint32_t kind;     /* 0: buffer function, 1: value function */
    uint32_t function; /* index into the table above */
    uint32_t a, b;     /* value function: arguments. buffer function: a = n */
    uint32_t offset, length;
};

static _Alignas(16) uint8_t image[1 << 20];

static long syscall3(long number, long a, long b, long c) {
#if defined(__x86_64__)
    long result;
    __asm__ volatile("syscall" : "=a"(result) : "a"(number), "D"(a), "S"(b), "d"(c)
                     : "rcx", "r11", "memory");
    return result;
#else
    register long x8 __asm__("x8") = number;
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2) : "memory");
    return x0;
#endif
}

#if defined(__x86_64__)
enum { SYS_READ = 0, SYS_WRITE = 1, SYS_EXIT = 60 };
#else
enum { SYS_READ = 63, SYS_WRITE = 64, SYS_EXIT = 93 };
#endif

static _Noreturn void quit(int status) {
    for (;;)
        syscall3(SYS_EXIT, status, 0, 0);
}

static void transfer(long number, long fd, uint8_t *p, long n) {
    while (n > 0) {
        long done = syscall3(number, fd, (long)p, n);
        if (done <= 0)
            quit(2);
        p += done;
        n -= done;
    }
}

__attribute__((used)) _Noreturn void harness_main(void) {
    struct request r;
    uint32_t result = 0;
    transfer(SYS_READ, 0, (uint8_t *)&r, sizeof r);
    if (r.length > sizeof image || r.offset > r.length)
        quit(3);
    transfer(SYS_READ, 0, image, r.length);
    if (r.kind == 0 && r.function < sizeof buffer_functions / sizeof *buffer_functions)
        buffer_functions[r.function]((uint32_t *)(void *)(image + r.offset), r.a);
    else if (r.kind == 1 && r.function < sizeof value_functions / sizeof *value_functions)
        result = value_functions[r.function](r.a, r.b);
    else
        quit(4);
    transfer(SYS_WRITE, 1, (uint8_t *)&result, sizeof result);
    transfer(SYS_WRITE, 1, image, r.length);
    quit(0);
}

#if defined(__x86_64__)
__asm__(".globl _start\n_start:\n  xor %ebp, %ebp\n  and $-16, %rsp\n  call harness_main\n");
#else
__asm__(".globl _start\n_start:\n  mov x29, xzr\n  bl harness_main\n");
#endif
