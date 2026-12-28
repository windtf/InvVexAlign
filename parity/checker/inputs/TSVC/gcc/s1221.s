  .text
  .globl s1221
  .type s1221, @function

#! file-offset 0x3be0
#! rip-offset  0x603be0
#! capacity    80 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.s1221:                         #        0x603be0  0      OPC=<label>          
  leal (,%rdi,8), %eax          #  1     0x603be0  7      OPC=leal_r32_m16     
  cmpl $0x4, %eax               #  2     0x603be7  3      OPC=cmpl_r32_imm8    
  jle .L_603c22                 #  3     0x603bea  2      OPC=jle_label        
  subl $0x8, %eax               #  4     0x603bec  3      OPC=subl_r32_imm8    
  movdqa -0x2b77(%rip), %xmm0   #  5     0x603bef  8      OPC=movdqa_xmm_m128  
  shrl $0x2, %eax               #  6     0x603bf7  3      OPC=shrl_r32_imm8    
  xorl %edx, %edx               #  7     0x603bfa  2      OPC=xorl_r32_r32     
  leal 0x1(%rax), %ecx          #  8     0x603bfc  3      OPC=leal_r32_m16     
  xorl %eax, %eax               #  9     0x603bff  2      OPC=xorl_r32_r32     
  nop                           #  10    0x603c01  1      OPC=nop              
  nop                           #  11    0x603c02  1      OPC=nop              
  nop                           #  12    0x603c03  1      OPC=nop              
  nop                           #  13    0x603c04  1      OPC=nop              
  nop                           #  14    0x603c05  1      OPC=nop              
  nop                           #  15    0x603c06  1      OPC=nop              
  nop                           #  16    0x603c07  1      OPC=nop              
.L_603c08:                      #        0x603c08  0      OPC=<label>          
  addl $0x1, %edx               #  17    0x603c08  3      OPC=addl_r32_imm8    
  paddd 0x601290(%rax), %xmm0   #  18    0x603c0b  8      OPC=paddd_xmm_m128   
  addq $0x10, %rax              #  19    0x603c13  4      OPC=addq_r64_imm8    
  movaps %xmm0, 0x601080(%rax)  #  20    0x603c17  7      OPC=movaps_m128_xmm  
  cmpl %edx, %ecx               #  21    0x603c1e  2      OPC=cmpl_r32_r32     
  ja .L_603c08                  #  22    0x603c20  2      OPC=ja_label         
.L_603c22:                      #        0x603c22  0      OPC=<label>          
  xorl %eax, %eax               #  23    0x603c22  2      OPC=xorl_r32_r32     
  retq                          #  24    0x603c24  1      OPC=retq             
  nop                           #  25    0x603c25  1      OPC=nop              
  nop                           #  26    0x603c26  1      OPC=nop              
  nop                           #  27    0x603c27  1      OPC=nop              
  nop                           #  28    0x603c28  1      OPC=nop              
  nop                           #  29    0x603c29  1      OPC=nop              
  nop                           #  30    0x603c2a  1      OPC=nop              
  nop                           #  31    0x603c2b  1      OPC=nop              
  nop                           #  32    0x603c2c  1      OPC=nop              
  nop                           #  33    0x603c2d  1      OPC=nop              
  nop                           #  34    0x603c2e  1      OPC=nop              
  nop                           #  35    0x603c2f  1      OPC=nop              
                                                                               
.size s1221, .-s1221

