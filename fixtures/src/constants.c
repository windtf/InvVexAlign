/* Sixteen bytes that nothing may write, read with an instruction that needs an aligned address and with one that does not.
 *
 * Every function gives back the first four of them. Where they are all zeros, only a fault can tell two functions apart.
 * tests/lifting/test_constants.py says which one the processor stops. AArch64 loads sixteen bytes from anywhere.
 */

static const unsigned char zeros[64] __attribute__((aligned(64), used)) = {0};
static const unsigned char bytes[64] __attribute__((aligned(64), used)) = {
    0x10, 0x21, 0x32, 0x43, 0x54, 0x65, 0x76, 0x87, 0x98, 0xA9, 0xBA, 0xCB, 0xDC, 0xED, 0xFE, 0x0F, /* and then more of them */
    0x1F, 0x2E, 0x3D, 0x4C, 0x5B, 0x6A, 0x79, 0x88, 0x97, 0xA6, 0xB5, 0xC4, 0xD3, 0xE2, 0xF1, 0x01,
};

#define FUNCTION(name, body) __asm__(".globl " #name "\n.type " #name ", %function\n" #name ":\n" body "\n.size " #name ", . - " #name)

#ifdef __x86_64__

/* The address is a part of the instruction, or it is in a register, or the caller gives the distance from the start of the table. */
#define BY_NAME(name, load, table, offset) FUNCTION(name, load " " table "+" #offset "(%rip), %xmm0\n movd %xmm0, %eax\n ret")
#define BY_REGISTER(name, load, table, offset) FUNCTION(name, "leaq " table "(%rip), %rdx\n " load " " #offset "(%rdx), %xmm0\n movd %xmm0, %eax\n ret")
#define BY_INPUT(name, load, table) FUNCTION(name, "leaq " table "(%rip), %rdx\n " load " (%rdx, %rdi), %xmm0\n movd %xmm0, %eax\n ret")

#define EACH(load, name, table)                                                                                                                          \
    BY_NAME(name##_0, load, #table, 0);                                                                                                                  \
    BY_NAME(name##_1, load, #table, 1);                                                                                                                  \
    BY_NAME(name##_16, load, #table, 16);                                                                                                                \
    BY_REGISTER(name##_by_register_0, load, #table, 0);                                                                                                  \
    BY_REGISTER(name##_by_register_1, load, #table, 1);                                                                                                  \
    BY_INPUT(name##_by_input, load, #table)

EACH("movaps", aligned_zeros, zeros);
EACH("movups", any_zeros, zeros);
EACH("movdqa", aligned_bytes, bytes);
EACH("movdqu", any_bytes, bytes);

/* An operation with an operand in memory needs an aligned one as well. */
FUNCTION(add_zeros_1, "pxor %xmm0, %xmm0\n paddd zeros+1(%rip), %xmm0\n movd %xmm0, %eax\n ret");

/* The load that faults is behind a test. */
FUNCTION(aligned_zeros_1_if, "testl %edi, %edi\n je 1f\n movaps zeros+1(%rip), %xmm0\n 1: xorl %eax, %eax\n ret");

#else

#define FIXED(name, table, offset) FUNCTION(name, "adrp x1, " #table "\n add x1, x1, :lo12:" #table "\n add x1, x1, #" #offset "\n ldr q0, [x1]\n fmov w0, s0\n ret")
FIXED(any_zeros_0, zeros, 0);
FIXED(any_zeros_1, zeros, 1);
FIXED(any_bytes_0, bytes, 0);
FIXED(any_bytes_1, bytes, 1);

#endif

FUNCTION(zero,
#ifdef __x86_64__
         "xorl %eax, %eax\n ret");
#else
         "mov w0, wzr\n ret");
#endif
