  .text
  .globl vpvpv
  .type vpvpv, @function

#! file-offset 0x4780
#! rip-offset  0x604780
#! capacity    80 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.vpvpv:                         #        0x604780  0      OPC=<label>          
  leal (,%rdi,8), %eax          #  1     0x604780  7      OPC=leal_r32_m16     
  testl %eax, %eax              #  2     0x604787  2      OPC=testl_r32_r32    
  jle .L_6047ca                 #  3     0x604789  2      OPC=jle_label        
  subl $0x4, %eax               #  4     0x60478b  3      OPC=subl_r32_imm8    
  xorl %edx, %edx               #  5     0x60478e  2      OPC=xorl_r32_r32     
  shrl $0x2, %eax               #  6     0x604790  3      OPC=shrl_r32_imm8    
  leal 0x1(%rax), %ecx          #  7     0x604793  3      OPC=leal_r32_m16     
  xorl %eax, %eax               #  8     0x604796  2      OPC=xorl_r32_r32     
  nop                           #  9     0x604798  1      OPC=nop              
  nop                           #  10    0x604799  1      OPC=nop              
  nop                           #  11    0x60479a  1      OPC=nop              
  nop                           #  12    0x60479b  1      OPC=nop              
  nop                           #  13    0x60479c  1      OPC=nop              
  nop                           #  14    0x60479d  1      OPC=nop              
  nop                           #  15    0x60479e  1      OPC=nop              
  nop                           #  16    0x60479f  1      OPC=nop              
.L_6047a0:                      #        0x6047a0  0      OPC=<label>          
  movdqa 0x601280(%rax), %xmm0  #  17    0x6047a0  8      OPC=movdqa_xmm_m128  
  addl $0x1, %edx               #  18    0x6047a8  3      OPC=addl_r32_imm8    
  addq $0x10, %rax              #  19    0x6047ab  4      OPC=addq_r64_imm8    
  paddd 0x601470(%rax), %xmm0   #  20    0x6047af  8      OPC=paddd_xmm_m128   
  paddd 0x601070(%rax), %xmm0   #  21    0x6047b7  8      OPC=paddd_xmm_m128   
  movaps %xmm0, 0x601070(%rax)  #  22    0x6047bf  7      OPC=movaps_m128_xmm  
  cmpl %ecx, %edx               #  23    0x6047c6  2      OPC=cmpl_r32_r32     
  jb .L_6047a0                  #  24    0x6047c8  2      OPC=jb_label         
.L_6047ca:                      #        0x6047ca  0      OPC=<label>          
  xorl %eax, %eax               #  25    0x6047ca  2      OPC=xorl_r32_r32     
  retq                          #  26    0x6047cc  1      OPC=retq             
  nop                           #  27    0x6047cd  1      OPC=nop              
  nop                           #  28    0x6047ce  1      OPC=nop              
  nop                           #  29    0x6047cf  1      OPC=nop              
                                                                               
.size vpvpv, .-vpvpv

