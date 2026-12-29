/* One instruction in two encodings: from one register to another, MOVSS can be a load or a store.
 *
 * Either way it changes only the lowest of four numbers. VEX took the other three from register 0 if it was a store.
 */

#define FUNCTION(name, body) __asm__(".globl " #name "\n.type " #name ", %function\n" #name ":\n" body "\n.size " #name ", . - " #name)

#ifdef __x86_64__

/* X in every lane of xmm0, and Y in every lane of xmm1. Then the lowest one comes from xmm0, and the next one is the result. */
#define MERGE(name, move) FUNCTION(name, "movd %edi, %xmm0\n pshufd $0, %xmm0, %xmm0\n movd %esi, %xmm1\n pshufd $0, %xmm1, %xmm1\n " move " %xmm0, %xmm1\n pextrd $1, %xmm1, %eax\n ret")

MERGE(merge_like_a_load, "movss");
MERGE(merge_like_a_store, "movss.s");
FUNCTION(first, "movl %edi, %eax\n ret");
FUNCTION(second, "movl %esi, %eax\n ret");

#else

FUNCTION(first, "ret");
FUNCTION(second, "mov w0, w1\n ret");

#endif
