  .text
  .globl s122
  .type s122, @function

#! file-offset 0x3600
#! rip-offset  0x603600
#! capacity    64 bytes

# Text                          #  Line  RIP       Bytes  Opcode              
.s122:                          #        0x603600  0      OPC=<label>         
  leal (,%rdi,8), %eax          #  1     0x603600  7      OPC=leal_r32_m16    
  cmpl $0x2, %eax               #  2     0x603607  3      OPC=cmpl_r32_imm8   
  jl .L_603633                  #  3     0x60360a  2      OPC=jl_label        
  leal -0x1(,%rdi,8), %eax      #  4     0x60360c  7      OPC=leal_r32_m16    
  movl $0x601084, %ecx          #  5     0x603613  5      OPC=movl_r32_imm32  
  nop                           #  6     0x603618  1      OPC=nop             
  nop                           #  7     0x603619  1      OPC=nop             
  nop                           #  8     0x60361a  1      OPC=nop             
  nop                           #  9     0x60361b  1      OPC=nop             
  nop                           #  10    0x60361c  1      OPC=nop             
  nop                           #  11    0x60361d  1      OPC=nop             
  nop                           #  12    0x60361e  1      OPC=nop             
  nop                           #  13    0x60361f  1      OPC=nop             
.L_603620:                      #        0x603620  0      OPC=<label>         
  cltq                          #  14    0x603620  2      OPC=cltq            
  movl 0x601280(,%rax,4), %edx  #  15    0x603622  7      OPC=movl_r32_m32    
  addl %edx, (%rcx)             #  16    0x603629  2      OPC=addl_m32_r32    
  addq $0x4, %rcx               #  17    0x60362b  4      OPC=addq_r64_imm8   
  decl %eax                     #  18    0x60362f  2      OPC=decl_r32        
  jne .L_603620                 #  19    0x603631  2      OPC=jne_label       
.L_603633:                      #        0x603633  0      OPC=<label>         
  xorl %eax, %eax               #  20    0x603633  2      OPC=xorl_r32_r32    
  retq                          #  21    0x603635  1      OPC=retq            
  nop                           #  22    0x603636  1      OPC=nop             
  nop                           #  23    0x603637  1      OPC=nop             
  nop                           #  24    0x603638  1      OPC=nop             
  nop                           #  25    0x603639  1      OPC=nop             
  nop                           #  26    0x60363a  1      OPC=nop             
  nop                           #  27    0x60363b  1      OPC=nop             
  nop                           #  28    0x60363c  1      OPC=nop             
  nop                           #  29    0x60363d  1      OPC=nop             
  nop                           #  30    0x60363e  1      OPC=nop             
  nop                           #  31    0x60363f  1      OPC=nop             
                                                                              
.size s122, .-s122

