  .text
  .globl s1281
  .type s1281, @function

#! file-offset 0x41c0
#! rip-offset  0x6041c0
#! capacity    128 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.s1281:                         #        0x6041c0  0      OPC=<label>          
  leal (,%rdi,8), %eax          #  1     0x6041c0  7      OPC=leal_r32_m16     
  testl %eax, %eax              #  2     0x6041c7  2      OPC=testl_r32_r32    
  jle .L_604233                 #  3     0x6041c9  2      OPC=jle_label        
  subl $0x4, %eax               #  4     0x6041cb  3      OPC=subl_r32_imm8    
  pcmpeqd %xmm2, %xmm2          #  5     0x6041ce  4      OPC=pcmpeqd_xmm_xmm  
  shrl $0x2, %eax               #  6     0x6041d2  3      OPC=shrl_r32_imm8    
  xorl %edx, %edx               #  7     0x6041d5  2      OPC=xorl_r32_r32     
  leal 0x1(%rax), %ecx          #  8     0x6041d7  3      OPC=leal_r32_m16     
  xorl %eax, %eax               #  9     0x6041da  2      OPC=xorl_r32_r32     
  nop                           #  10    0x6041dc  1      OPC=nop              
  nop                           #  11    0x6041dd  1      OPC=nop              
  nop                           #  12    0x6041de  1      OPC=nop              
  nop                           #  13    0x6041df  1      OPC=nop              
.L_6041e0:                      #        0x6041e0  0      OPC=<label>          
  movdqa 0x601280(%rax), %xmm0  #  14    0x6041e0  8      OPC=movdqa_xmm_m128  
  addl $0x1, %edx               #  15    0x6041e8  3      OPC=addl_r32_imm8    
  addq $0x10, %rax              #  16    0x6041eb  4      OPC=addq_r64_imm8    
  movdqa 0x601470(%rax), %xmm1  #  17    0x6041ef  8      OPC=movdqa_xmm_m128  
  pmulld %xmm0, %xmm1           #  18    0x6041f7  5      OPC=pmulld_xmm_xmm   
  movdqa 0x601070(%rax), %xmm0  #  19    0x6041fc  8      OPC=movdqa_xmm_m128  
  pmulld 0x601670(%rax), %xmm0  #  20    0x604204  9      OPC=pmulld_xmm_m128  
  paddd %xmm1, %xmm0            #  21    0x60420d  4      OPC=paddd_xmm_xmm    
  paddd 0x601870(%rax), %xmm0   #  22    0x604211  8      OPC=paddd_xmm_m128   
  movdqa %xmm0, %xmm1           #  23    0x604219  4      OPC=movdqa_xmm_xmm   
  movaps %xmm0, 0x601270(%rax)  #  24    0x60421d  7      OPC=movaps_m128_xmm  
  paddd %xmm2, %xmm1            #  25    0x604224  4      OPC=paddd_xmm_xmm    
  movaps %xmm1, 0x601070(%rax)  #  26    0x604228  7      OPC=movaps_m128_xmm  
  cmpl %ecx, %edx               #  27    0x60422f  2      OPC=cmpl_r32_r32     
  jb .L_6041e0                  #  28    0x604231  2      OPC=jb_label         
.L_604233:                      #        0x604233  0      OPC=<label>          
  xorl %eax, %eax               #  29    0x604233  2      OPC=xorl_r32_r32     
  retq                          #  30    0x604235  1      OPC=retq             
  nop                           #  31    0x604236  1      OPC=nop              
  nop                           #  32    0x604237  1      OPC=nop              
  nop                           #  33    0x604238  1      OPC=nop              
  nop                           #  34    0x604239  1      OPC=nop              
  nop                           #  35    0x60423a  1      OPC=nop              
  nop                           #  36    0x60423b  1      OPC=nop              
  nop                           #  37    0x60423c  1      OPC=nop              
  nop                           #  38    0x60423d  1      OPC=nop              
  nop                           #  39    0x60423e  1      OPC=nop              
  nop                           #  40    0x60423f  1      OPC=nop              
                                                                               
.size s1281, .-s1281

