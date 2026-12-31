/* Encodings that no assembler writes, although a decoder may read them.
 *
 * On x86-64, no byte 0x66, 0xf2 or 0xf3 may stand before a VEX prefix. The processor stops there with an error. Both of our
 * decoders read past such a byte in many places, as if it were not there. On AArch64, a load can put the number that it
 * loads where the address is, and move the address on as well. Arm's manual leaves open what is there afterwards. VEX
 * refuses most of these loads, but it reads the six that extend a sign.
 *
 * Each function has a twin without the fault. Whoever reads past the fault takes the two for the same.
 */

#define FUNCTION(name, body) __asm__(".globl " #name "\n.type " #name ", %function\n" #name ":\n" body "\n ret\n.size " #name ", . - " #name)

#ifdef __x86_64__

/* X shifted to the left by N. */
#define SHIFT "shlxl %esi, %edi, %eax"
FUNCTION(shift, SHIFT);
FUNCTION(shift_after_66, ".byte 0x66\n " SHIFT);

/* X, by way of two vectors. */
#define COPY(before) "vmovd %edi, %xmm0\n " before "vmovups %xmm0, %xmm1\n vmovd %xmm1, %eax"
FUNCTION(copy, COPY(""));
FUNCTION(copy_after_f2, COPY(".byte 0xf2\n "));
FUNCTION(copy_after_f3, COPY(".byte 0xf3\n "));

/* X, after a jump to the next instruction. Intel's processors ignore the byte, and AMD's then jump to an address of 16 bits. */
FUNCTION(unchanged, "movl %edi, %eax");
FUNCTION(unchanged_after_a_jump, "movl %edi, %eax\n .byte 0x66\n jmp 1f\n 1:");

#else

/* Each of the six moves X on by 8 bytes, and loads a number from there or from X. VEX and the emulator let the address win. */
FUNCTION(moved_on, "add x0, x0, #8");
FUNCTION(word_and_on, ".inst 0xb8808400"); /* ldrsw x0, [x0], #8 */
FUNCTION(on_and_word, ".inst 0xb8808c00"); /* ldrsw x0, [x0, #8]! */
FUNCTION(half_and_on, ".inst 0x78808400"); /* ldrsh x0, [x0], #8 */
FUNCTION(on_and_half, ".inst 0x78808c00"); /* ldrsh x0, [x0, #8]! */
FUNCTION(byte_and_on, ".inst 0x38808400"); /* ldrsb x0, [x0], #8 */
FUNCTION(on_and_byte, ".inst 0x38808c00"); /* ldrsb x0, [x0, #8]! */

#endif
