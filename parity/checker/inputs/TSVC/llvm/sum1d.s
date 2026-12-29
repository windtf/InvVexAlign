  .text
  .globl sum1d
  .type sum1d, @function

#! file-offset 0x3040
#! rip-offset  0x603040
#! capacity    144 bytes

# Text                            #  Line  RIP       Bytes  Opcode               
.sum1d:                           #        0x603040  0      OPC=<label>          
  xorl %eax, %eax                 #  1     0x603040  2      OPC=xorl_r32_r32     
  testl %edi, %edi                #  2     0x603042  2      OPC=testl_r32_r32    
  jle .L_6030ce                   #  3     0x603044  6      OPC=jle_label_1      
  leal (,%rdi,8), %ecx            #  4     0x60304a  7      OPC=leal_r32_m16     
  leal -0x1(,%rdi,8), %eax        #  5     0x603051  7      OPC=leal_r32_m16     
  incq %rax                       #  6     0x603058  3      OPC=incq_r64         
  cmpl $0x1, %ecx                 #  7     0x60305b  3      OPC=cmpl_r32_imm8    
  movl $0x1, %esi                 #  8     0x60305e  5      OPC=movl_r32_imm32   
  cmovgq %rax, %rsi               #  9     0x603063  4      OPC=cmovgq_r64_r64   
  xorl %edx, %edx                 #  10    0x603067  2      OPC=xorl_r32_r32     
  movq %rsi, %rax                 #  11    0x603069  3      OPC=movq_r64_r64     
  andq $0xfffffff8, %rax          #  12    0x60306c  4      OPC=andq_r64_imm8    
  pxor %xmm0, %xmm0               #  13    0x603070  4      OPC=pxor_xmm_xmm     
  pxor %xmm1, %xmm1               #  14    0x603074  4      OPC=pxor_xmm_xmm     
  je .L_60309e                    #  15    0x603078  2      OPC=je_label         
  nop                             #  16    0x60307a  1      OPC=nop              
  nop                             #  17    0x60307b  1      OPC=nop              
  nop                             #  18    0x60307c  1      OPC=nop              
  nop                             #  19    0x60307d  1      OPC=nop              
  nop                             #  20    0x60307e  1      OPC=nop              
  nop                             #  21    0x60307f  1      OPC=nop              
.L_603080:                        #        0x603080  0      OPC=<label>          
  paddd 0x601080(,%rdx,4), %xmm0  #  22    0x603080  9      OPC=paddd_xmm_m128   
  paddd 0x601090(,%rdx,4), %xmm1  #  23    0x603089  9      OPC=paddd_xmm_m128   
  addq $0x8, %rdx                 #  24    0x603092  4      OPC=addq_r64_imm8    
  cmpq %rdx, %rax                 #  25    0x603096  3      OPC=cmpq_r64_r64     
  jne .L_603080                   #  26    0x603099  2      OPC=jne_label        
  movq %rax, %rdx                 #  27    0x60309b  3      OPC=movq_r64_r64     
.L_60309e:                        #        0x60309e  0      OPC=<label>          
  paddd %xmm1, %xmm0              #  28    0x60309e  4      OPC=paddd_xmm_xmm    
  movdqa %xmm0, %xmm1             #  29    0x6030a2  4      OPC=movdqa_xmm_xmm   
  movhlps %xmm1, %xmm1            #  30    0x6030a6  3      OPC=movhlps_xmm_xmm  
  paddd %xmm0, %xmm1              #  31    0x6030a9  4      OPC=paddd_xmm_xmm    
  phaddd %xmm1, %xmm1             #  32    0x6030ad  5      OPC=phaddd_xmm_xmm   
  movd %xmm1, %eax                #  33    0x6030b2  4      OPC=movd_r32_xmm     
  cmpq %rdx, %rsi                 #  34    0x6030b6  3      OPC=cmpq_r64_r64     
  je .L_6030ce                    #  35    0x6030b9  2      OPC=je_label         
  nop                             #  36    0x6030bb  1      OPC=nop              
  nop                             #  37    0x6030bc  1      OPC=nop              
  nop                             #  38    0x6030bd  1      OPC=nop              
  nop                             #  39    0x6030be  1      OPC=nop              
  nop                             #  40    0x6030bf  1      OPC=nop              
.L_6030c0:                        #        0x6030c0  0      OPC=<label>          
  addl 0x601080(,%rdx,4), %eax    #  41    0x6030c0  7      OPC=addl_r32_m32     
  incq %rdx                       #  42    0x6030c7  3      OPC=incq_r64         
  cmpl %ecx, %edx                 #  43    0x6030ca  2      OPC=cmpl_r32_r32     
  jl .L_6030c0                    #  44    0x6030cc  2      OPC=jl_label         
.L_6030ce:                        #        0x6030ce  0      OPC=<label>          
  retq                            #  45    0x6030ce  1      OPC=retq             
  nop                             #  46    0x6030cf  1      OPC=nop              
                                                                                 
.size sum1d, .-sum1d

