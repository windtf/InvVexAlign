  .text
  .globl bitflip
  .type bitflip, @function

#! file-offset 0x4f6
#! rip-offset  0x4004f6
#! capacity    34 bytes

# Text                     #  Line  RIP       Bytes  Opcode             
.bitflip:                  #        0x4004f6  0      OPC=<label>        
  testl %esi, %esi         #  1     0x4004f6  2      OPC=testl_r32_r32  
  je .L_400516             #  2     0x4004f8  2      OPC=je_label       
  movq %rdi, %rax          #  3     0x4004fa  3      OPC=movq_r64_r64   
  subl $0x1, %esi          #  4     0x4004fd  3      OPC=subl_r32_imm8  
  leaq 0x4(,%rsi,4), %rdx  #  5     0x400500  8      OPC=leaq_r64_m16   
  addq %rdx, %rdi          #  6     0x400508  3      OPC=addq_r64_r64   
.L_40050b:                 #        0x40050b  0      OPC=<label>        
  notl (%rax)              #  7     0x40050b  2      OPC=notl_m32       
  addq $0x4, %rax          #  8     0x40050d  4      OPC=addq_r64_imm8  
  cmpq %rdi, %rax          #  9     0x400511  3      OPC=cmpq_r64_r64   
  jne .L_40050b            #  10    0x400514  2      OPC=jne_label      
.L_400516:                 #        0x400516  0      OPC=<label>        
  nop                      #  11    0x400516  1      OPC=nop            
  retq                     #  12    0x400517  1      OPC=retq           
                                                                        
.size bitflip, .-bitflip

