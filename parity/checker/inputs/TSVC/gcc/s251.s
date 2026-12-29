  .text
  .globl s251
  .type s251, @function

#! file-offset 0x3dc0
#! rip-offset  0x603dc0
#! capacity    96 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.s251:                          #        0x603dc0  0      OPC=<label>          
  leal (,%rdi,8), %eax          #  1     0x603dc0  7      OPC=leal_r32_m16     
  testl %eax, %eax              #  2     0x603dc7  2      OPC=testl_r32_r32    
  jle .L_603e10                 #  3     0x603dc9  2      OPC=jle_label        
  subl $0x4, %eax               #  4     0x603dcb  3      OPC=subl_r32_imm8    
  xorl %edx, %edx               #  5     0x603dce  2      OPC=xorl_r32_r32     
  shrl $0x2, %eax               #  6     0x603dd0  3      OPC=shrl_r32_imm8    
  leal 0x1(%rax), %ecx          #  7     0x603dd3  3      OPC=leal_r32_m16     
  xorl %eax, %eax               #  8     0x603dd6  2      OPC=xorl_r32_r32     
  nop                           #  9     0x603dd8  1      OPC=nop              
  nop                           #  10    0x603dd9  1      OPC=nop              
  nop                           #  11    0x603dda  1      OPC=nop              
  nop                           #  12    0x603ddb  1      OPC=nop              
  nop                           #  13    0x603ddc  1      OPC=nop              
  nop                           #  14    0x603ddd  1      OPC=nop              
  nop                           #  15    0x603dde  1      OPC=nop              
  nop                           #  16    0x603ddf  1      OPC=nop              
.L_603de0:                      #        0x603de0  0      OPC=<label>          
  movdqa 0x601480(%rax), %xmm0  #  17    0x603de0  8      OPC=movdqa_xmm_m128  
  addl $0x1, %edx               #  18    0x603de8  3      OPC=addl_r32_imm8    
  addq $0x10, %rax              #  19    0x603deb  4      OPC=addq_r64_imm8    
  pmulld 0x601670(%rax), %xmm0  #  20    0x603def  9      OPC=pmulld_xmm_m128  
  paddd 0x601270(%rax), %xmm0   #  21    0x603df8  8      OPC=paddd_xmm_m128   
  pmulld %xmm0, %xmm0           #  22    0x603e00  5      OPC=pmulld_xmm_xmm   
  movaps %xmm0, 0x601070(%rax)  #  23    0x603e05  7      OPC=movaps_m128_xmm  
  cmpl %ecx, %edx               #  24    0x603e0c  2      OPC=cmpl_r32_r32     
  jb .L_603de0                  #  25    0x603e0e  2      OPC=jb_label         
.L_603e10:                      #        0x603e10  0      OPC=<label>          
  xorl %eax, %eax               #  26    0x603e10  2      OPC=xorl_r32_r32     
  retq                          #  27    0x603e12  1      OPC=retq             
  nop                           #  28    0x603e13  1      OPC=nop              
  nop                           #  29    0x603e14  1      OPC=nop              
  nop                           #  30    0x603e15  1      OPC=nop              
  nop                           #  31    0x603e16  1      OPC=nop              
  nop                           #  32    0x603e17  1      OPC=nop              
  nop                           #  33    0x603e18  1      OPC=nop              
  nop                           #  34    0x603e19  1      OPC=nop              
  nop                           #  35    0x603e1a  1      OPC=nop              
  nop                           #  36    0x603e1b  1      OPC=nop              
  nop                           #  37    0x603e1c  1      OPC=nop              
  nop                           #  38    0x603e1d  1      OPC=nop              
  nop                           #  39    0x603e1e  1      OPC=nop              
  nop                           #  40    0x603e1f  1      OPC=nop              
                                                                               
.size s251, .-s251

