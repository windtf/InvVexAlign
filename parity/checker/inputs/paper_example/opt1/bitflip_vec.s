  .text
  .globl bitflip_vec
  .type bitflip_vec, @function

#! file-offset 0x518
#! rip-offset  0x400518
#! capacity    33 bytes

# Text              #  Line  RIP       Bytes  Opcode             
.bitflip_vec:       #        0x400518  0      OPC=<label>        
  testb $0x1, %sil  #  1     0x400518  4      OPC=testb_r8_imm8  
  je .L_400527      #  2     0x40051c  2      OPC=je_label       
  notl (%rdi)       #  3     0x40051e  2      OPC=notl_m32       
  addq $0x4, %rdi   #  4     0x400520  4      OPC=addq_r64_imm8  
  subl $0x1, %esi   #  5     0x400524  3      OPC=subl_r32_imm8  
.L_400527:          #        0x400527  0      OPC=<label>        
  testl %esi, %esi  #  6     0x400527  2      OPC=testl_r32_r32  
  je .L_400537      #  7     0x400529  2      OPC=je_label       
.L_40052b:          #        0x40052b  0      OPC=<label>        
  notq (%rdi)       #  8     0x40052b  3      OPC=notq_m64       
  addq $0x8, %rdi   #  9     0x40052e  4      OPC=addq_r64_imm8  
  subl $0x2, %esi   #  10    0x400532  3      OPC=subl_r32_imm8  
  jne .L_40052b     #  11    0x400535  2      OPC=jne_label      
.L_400537:          #        0x400537  0      OPC=<label>        
  nop               #  12    0x400537  1      OPC=nop            
  retq              #  13    0x400538  1      OPC=retq           
                                                                 
.size bitflip_vec, .-bitflip_vec

