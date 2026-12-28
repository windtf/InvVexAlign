  .text
  .globl bitflip_same
  .type bitflip_same, @function

#! file-offset 0x78
#! rip-offset  0x400078
#! capacity    39 bytes

# Text              #  Line  RIP       Bytes  Opcode             
.bitflip_same:      #        0x400078  0      OPC=<label>        
  movl %esi, %r8d   #  1     0x400078  3      OPC=movl_r32_r32   
  shrl $0xa, %r8d   #  2     0x40007b  4      OPC=shrl_r32_imm8  
  testb $0x1, %sil  #  3     0x40007f  4      OPC=testb_r8_imm8  
  je .L_40008e      #  4     0x400083  2      OPC=je_label       
  notl (%rdi)       #  5     0x400085  2      OPC=notl_m32       
  addq $0x4, %rdi   #  6     0x400087  4      OPC=addq_r64_imm8  
  subl $0x1, %esi   #  7     0x40008b  3      OPC=subl_r32_imm8  
.L_40008e:          #        0x40008e  0      OPC=<label>        
  testl %esi, %esi  #  8     0x40008e  2      OPC=testl_r32_r32  
  je .L_40009e      #  9     0x400090  2      OPC=je_label       
.L_400092:          #        0x400092  0      OPC=<label>        
  notq (%rdi)       #  10    0x400092  3      OPC=notq_m64       
  addq $0x8, %rdi   #  11    0x400095  4      OPC=addq_r64_imm8  
  subl $0x2, %esi   #  12    0x400099  3      OPC=subl_r32_imm8  
  jne .L_400092     #  13    0x40009c  2      OPC=jne_label      
.L_40009e:          #        0x40009e  0      OPC=<label>        
  retq              #  14    0x40009e  1      OPC=retq           
                                                                 
.size bitflip_same, .-bitflip_same

