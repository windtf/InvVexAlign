  .text
  .globl sum1d
  .type sum1d, @function

#! file-offset 0x3050
#! rip-offset  0x603050
#! capacity    96 bytes

# Text                         #  Line  RIP       Bytes  Opcode               
.sum1d:                        #        0x603050  0      OPC=<label>          
  leal (,%rdi,8), %eax         #  1     0x603050  7      OPC=leal_r32_m16     
  testl %eax, %eax             #  2     0x603057  2      OPC=testl_r32_r32    
  jle .L_6030a6                #  3     0x603059  2      OPC=jle_label        
  subl $0x4, %eax              #  4     0x60305b  3      OPC=subl_r32_imm8    
  pxor %xmm0, %xmm0            #  5     0x60305e  4      OPC=pxor_xmm_xmm     
  shrl $0x2, %eax              #  6     0x603062  3      OPC=shrl_r32_imm8    
  leal 0x1(%rax), %ecx         #  7     0x603065  3      OPC=leal_r32_m16     
  xorl %eax, %eax              #  8     0x603068  2      OPC=xorl_r32_r32     
  nop                          #  9     0x60306a  1      OPC=nop              
  nop                          #  10    0x60306b  1      OPC=nop              
  nop                          #  11    0x60306c  1      OPC=nop              
  nop                          #  12    0x60306d  1      OPC=nop              
  nop                          #  13    0x60306e  1      OPC=nop              
  nop                          #  14    0x60306f  1      OPC=nop              
.L_603070:                     #        0x603070  0      OPC=<label>          
  movq %rax, %rdx              #  15    0x603070  3      OPC=movq_r64_r64     
  addq $0x1, %rax              #  16    0x603073  4      OPC=addq_r64_imm8    
  shlq $0x4, %rdx              #  17    0x603077  4      OPC=shlq_r64_imm8    
  cmpl %eax, %ecx              #  18    0x60307b  2      OPC=cmpl_r32_r32     
  paddd 0x601080(%rdx), %xmm0  #  19    0x60307d  8      OPC=paddd_xmm_m128   
  ja .L_603070                 #  20    0x603085  2      OPC=ja_label         
  movdqa %xmm0, %xmm1          #  21    0x603087  4      OPC=movdqa_xmm_xmm   
  psrldq $0x8, %xmm1           #  22    0x60308b  5      OPC=psrldq_xmm_imm8  
  paddd %xmm1, %xmm0           #  23    0x603090  4      OPC=paddd_xmm_xmm    
  movdqa %xmm0, %xmm1          #  24    0x603094  4      OPC=movdqa_xmm_xmm   
  psrldq $0x4, %xmm1           #  25    0x603098  5      OPC=psrldq_xmm_imm8  
  paddd %xmm1, %xmm0           #  26    0x60309d  4      OPC=paddd_xmm_xmm    
  movd %xmm0, %eax             #  27    0x6030a1  4      OPC=movd_r32_xmm     
  retq                         #  28    0x6030a5  1      OPC=retq             
.L_6030a6:                     #        0x6030a6  0      OPC=<label>          
  xorl %eax, %eax              #  29    0x6030a6  2      OPC=xorl_r32_r32     
  retq                         #  30    0x6030a8  1      OPC=retq             
  nop                          #  31    0x6030a9  1      OPC=nop              
  nop                          #  32    0x6030aa  1      OPC=nop              
  nop                          #  33    0x6030ab  1      OPC=nop              
  nop                          #  34    0x6030ac  1      OPC=nop              
  nop                          #  35    0x6030ad  1      OPC=nop              
  nop                          #  36    0x6030ae  1      OPC=nop              
  nop                          #  37    0x6030af  1      OPC=nop              
                                                                              
.size sum1d, .-sum1d

