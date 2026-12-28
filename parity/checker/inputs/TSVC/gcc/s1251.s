  .text
  .globl s1251
  .type s1251, @function

#! file-offset 0x3e20
#! rip-offset  0x603e20
#! capacity    112 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.s1251:                         #        0x603e20  0      OPC=<label>          
  leal (,%rdi,8), %eax          #  1     0x603e20  7      OPC=leal_r32_m16     
  testl %eax, %eax              #  2     0x603e27  2      OPC=testl_r32_r32    
  jle .L_603e82                 #  3     0x603e29  2      OPC=jle_label        
  subl $0x4, %eax               #  4     0x603e2b  3      OPC=subl_r32_imm8    
  xorl %edx, %edx               #  5     0x603e2e  2      OPC=xorl_r32_r32     
  shrl $0x2, %eax               #  6     0x603e30  3      OPC=shrl_r32_imm8    
  leal 0x1(%rax), %ecx          #  7     0x603e33  3      OPC=leal_r32_m16     
  xorl %eax, %eax               #  8     0x603e36  2      OPC=xorl_r32_r32     
  nop                           #  9     0x603e38  1      OPC=nop              
  nop                           #  10    0x603e39  1      OPC=nop              
  nop                           #  11    0x603e3a  1      OPC=nop              
  nop                           #  12    0x603e3b  1      OPC=nop              
  nop                           #  13    0x603e3c  1      OPC=nop              
  nop                           #  14    0x603e3d  1      OPC=nop              
  nop                           #  15    0x603e3e  1      OPC=nop              
  nop                           #  16    0x603e3f  1      OPC=nop              
.L_603e40:                      #        0x603e40  0      OPC=<label>          
  movdqa 0x601280(%rax), %xmm0  #  17    0x603e40  8      OPC=movdqa_xmm_m128  
  addl $0x1, %edx               #  18    0x603e48  3      OPC=addl_r32_imm8    
  addq $0x10, %rax              #  19    0x603e4b  4      OPC=addq_r64_imm8    
  movdqa 0x601070(%rax), %xmm1  #  20    0x603e4f  8      OPC=movdqa_xmm_m128  
  paddd 0x601470(%rax), %xmm0   #  21    0x603e57  8      OPC=paddd_xmm_m128   
  pmulld 0x601870(%rax), %xmm0  #  22    0x603e5f  9      OPC=pmulld_xmm_m128  
  paddd 0x601670(%rax), %xmm1   #  23    0x603e68  8      OPC=paddd_xmm_m128   
  movaps %xmm0, 0x601070(%rax)  #  24    0x603e70  7      OPC=movaps_m128_xmm  
  movaps %xmm1, 0x601270(%rax)  #  25    0x603e77  7      OPC=movaps_m128_xmm  
  cmpl %ecx, %edx               #  26    0x603e7e  2      OPC=cmpl_r32_r32     
  jb .L_603e40                  #  27    0x603e80  2      OPC=jb_label         
.L_603e82:                      #        0x603e82  0      OPC=<label>          
  xorl %eax, %eax               #  28    0x603e82  2      OPC=xorl_r32_r32     
  retq                          #  29    0x603e84  1      OPC=retq             
  nop                           #  30    0x603e85  1      OPC=nop              
  nop                           #  31    0x603e86  1      OPC=nop              
  nop                           #  32    0x603e87  1      OPC=nop              
  nop                           #  33    0x603e88  1      OPC=nop              
  nop                           #  34    0x603e89  1      OPC=nop              
  nop                           #  35    0x603e8a  1      OPC=nop              
  nop                           #  36    0x603e8b  1      OPC=nop              
  nop                           #  37    0x603e8c  1      OPC=nop              
  nop                           #  38    0x603e8d  1      OPC=nop              
  nop                           #  39    0x603e8e  1      OPC=nop              
  nop                           #  40    0x603e8f  1      OPC=nop              
                                                                               
.size s1251, .-s1251

