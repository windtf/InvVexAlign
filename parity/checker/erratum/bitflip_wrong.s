  .text
  .globl bitflip_wrong
  .type bitflip_wrong, @function

#! file-offset 0x9f
#! rip-offset  0x40009f
#! capacity    43 bytes

# Text                  #  Line  RIP       Bytes  Opcode             
.bitflip_wrong:         #        0x40009f  0      OPC=<label>        
  movl %esi, %r8d       #  1     0x40009f  3      OPC=movl_r32_r32   
  shrl $0xa, %r8d       #  2     0x4000a2  4      OPC=shrl_r32_imm8  
  testb $0x1, %sil      #  3     0x4000a6  4      OPC=testb_r8_imm8  
  je .L_4000b5          #  4     0x4000aa  2      OPC=je_label       
  notl (%rdi)           #  5     0x4000ac  2      OPC=notl_m32       
  addq $0x4, %rdi       #  6     0x4000ae  4      OPC=addq_r64_imm8  
  subl $0x1, %esi       #  7     0x4000b2  3      OPC=subl_r32_imm8  
.L_4000b5:              #        0x4000b5  0      OPC=<label>        
  testl %esi, %esi      #  8     0x4000b5  2      OPC=testl_r32_r32  
  je .L_4000c9          #  9     0x4000b7  2      OPC=je_label       
.L_4000b9:              #        0x4000b9  0      OPC=<label>        
  notq (%rdi)           #  10    0x4000b9  3      OPC=notq_m64       
  xorb %r8b, 0x7(%rdi)  #  11    0x4000bc  4      OPC=xorb_m8_r8     
  addq $0x8, %rdi       #  12    0x4000c0  4      OPC=addq_r64_imm8  
  subl $0x2, %esi       #  13    0x4000c4  3      OPC=subl_r32_imm8  
  jne .L_4000b9         #  14    0x4000c7  2      OPC=jne_label      
.L_4000c9:              #        0x4000c9  0      OPC=<label>        
  retq                  #  15    0x4000c9  1      OPC=retq           
                                                                     
.size bitflip_wrong, .-bitflip_wrong

