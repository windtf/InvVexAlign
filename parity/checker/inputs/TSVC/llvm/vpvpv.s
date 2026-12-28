  .text
  .globl vpvpv
  .type vpvpv, @function

#! file-offset 0x43f0
#! rip-offset  0x6043f0
#! capacity    176 bytes

# Text                             #  Line  RIP       Bytes  Opcode               
.vpvpv:                            #        0x6043f0  0      OPC=<label>          
  testl %edi, %edi                 #  1     0x6043f0  2      OPC=testl_r32_r32    
  jle .L_60449c                    #  2     0x6043f2  6      OPC=jle_label_1      
  leal (,%rdi,8), %eax             #  3     0x6043f8  7      OPC=leal_r32_m16     
  leal -0x1(,%rdi,8), %ecx         #  4     0x6043ff  7      OPC=leal_r32_m16     
  incq %rcx                        #  5     0x604406  3      OPC=incq_r64         
  cmpl $0x1, %eax                  #  6     0x604409  3      OPC=cmpl_r32_imm8    
  movl $0x1, %edx                  #  7     0x60440c  5      OPC=movl_r32_imm32   
  cmovgq %rcx, %rdx                #  8     0x604411  4      OPC=cmovgq_r64_r64   
  xorl %ecx, %ecx                  #  9     0x604415  2      OPC=xorl_r32_r32     
  movq %rdx, %rsi                  #  10    0x604417  3      OPC=movq_r64_r64     
  andq $0xfffffff8, %rsi           #  11    0x60441a  4      OPC=andq_r64_imm8    
  je .L_604478                     #  12    0x60441e  2      OPC=je_label         
.L_604420:                         #        0x604420  0      OPC=<label>          
  movdqa 0x601480(,%rcx,4), %xmm0  #  13    0x604420  9      OPC=movdqa_xmm_m128  
  movdqa 0x601490(,%rcx,4), %xmm1  #  14    0x604429  9      OPC=movdqa_xmm_m128  
  paddd 0x601280(,%rcx,4), %xmm0   #  15    0x604432  9      OPC=paddd_xmm_m128   
  paddd 0x601290(,%rcx,4), %xmm1   #  16    0x60443b  9      OPC=paddd_xmm_m128   
  movdqa 0x601090(,%rcx,4), %xmm2  #  17    0x604444  9      OPC=movdqa_xmm_m128  
  paddd 0x601080(,%rcx,4), %xmm0   #  18    0x60444d  9      OPC=paddd_xmm_m128   
  paddd %xmm1, %xmm2               #  19    0x604456  4      OPC=paddd_xmm_xmm    
  movdqa %xmm0, 0x601080(,%rcx,4)  #  20    0x60445a  9      OPC=movdqa_m128_xmm  
  movdqa %xmm2, 0x601090(,%rcx,4)  #  21    0x604463  9      OPC=movdqa_m128_xmm  
  addq $0x8, %rcx                  #  22    0x60446c  4      OPC=addq_r64_imm8    
  cmpq %rcx, %rsi                  #  23    0x604470  3      OPC=cmpq_r64_r64     
  jne .L_604420                    #  24    0x604473  2      OPC=jne_label        
  movq %rsi, %rcx                  #  25    0x604475  3      OPC=movq_r64_r64     
.L_604478:                         #        0x604478  0      OPC=<label>          
  cmpq %rcx, %rdx                  #  26    0x604478  3      OPC=cmpq_r64_r64     
  je .L_60449c                     #  27    0x60447b  2      OPC=je_label         
  nop                              #  28    0x60447d  1      OPC=nop              
  nop                              #  29    0x60447e  1      OPC=nop              
  nop                              #  30    0x60447f  1      OPC=nop              
.L_604480:                         #        0x604480  0      OPC=<label>          
  movl 0x601480(,%rcx,4), %edx     #  31    0x604480  7      OPC=movl_r32_m32     
  addl 0x601280(,%rcx,4), %edx     #  32    0x604487  7      OPC=addl_r32_m32     
  addl %edx, 0x601080(,%rcx,4)     #  33    0x60448e  7      OPC=addl_m32_r32     
  incq %rcx                        #  34    0x604495  3      OPC=incq_r64         
  cmpl %eax, %ecx                  #  35    0x604498  2      OPC=cmpl_r32_r32     
  jl .L_604480                     #  36    0x60449a  2      OPC=jl_label         
.L_60449c:                         #        0x60449c  0      OPC=<label>          
  xorl %eax, %eax                  #  37    0x60449c  2      OPC=xorl_r32_r32     
  retq                             #  38    0x60449e  1      OPC=retq             
  nop                              #  39    0x60449f  1      OPC=nop              
                                                                                  
.size vpvpv, .-vpvpv

