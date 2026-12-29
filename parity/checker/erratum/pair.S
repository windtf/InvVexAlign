# bitflip_vec from the paper, and the same with one byte changed.
#
# r8b is zero for every length below 1024, and no test of the authors has more than 17 words.
# From there on, bitflip_wrong leaves another value in the last byte of each pair of words.
  .macro body wrong
  movl %esi, %r8d
  shrl $0xa, %r8d
  testb $0x1, %sil
  je 1f
  notl (%rdi)
  addq $0x4, %rdi
  subl $0x1, %esi
1:
  testl %esi, %esi
  je 3f
2:
  notq (%rdi)
  .if \wrong
  xorb %r8b, 0x7(%rdi)
  .endif
  addq $0x8, %rdi
  subl $0x2, %esi
  jne 2b
3:
  retq
  .endm

  .text
  .globl bitflip_same
  .type bitflip_same, @function
bitflip_same:
  body 0
  .size bitflip_same, .-bitflip_same

  .globl bitflip_wrong
  .type bitflip_wrong, @function
bitflip_wrong:
  body 1
  .size bitflip_wrong, .-bitflip_wrong
