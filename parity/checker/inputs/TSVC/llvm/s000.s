  .text
  .globl s000
  .type s000, @function

#! file-offset 0x30d0
#! rip-offset  0x6030d0
#! capacity    160 bytes

# Text                             #  Line  RIP       Bytes  Opcode               
.s000:                             #        0x6030d0  0      OPC=<label>          
  testl %edi, %edi                 #  1     0x6030d0  2      OPC=testl_r32_r32    
  jle .L_603167                    #  2     0x6030d2  6      OPC=jle_label_1      
  leal (,%rdi,8), %eax             #  3     0x6030d8  7      OPC=leal_r32_m16     
  leal -0x1(,%rdi,8), %ecx         #  4     0x6030df  7      OPC=leal_r32_m16     
  incq %rcx                        #  5     0x6030e6  3      OPC=incq_r64         
  cmpl $0x1, %eax                  #  6     0x6030e9  3      OPC=cmpl_r32_imm8    
  movl $0x1, %edx                  #  7     0x6030ec  5      OPC=movl_r32_imm32   
  cmovgq %rcx, %rdx                #  8     0x6030f1  4      OPC=cmovgq_r64_r64   
  xorl %ecx, %ecx                  #  9     0x6030f5  2      OPC=xorl_r32_r32     
  movq %rdx, %rsi                  #  10    0x6030f7  3      OPC=movq_r64_r64     
  andq $0xfffffff8, %rsi           #  11    0x6030fa  4      OPC=andq_r64_imm8    
  je .L_603148                     #  12    0x6030fe  2      OPC=je_label         
  movdqa -0x1488(%rip), %xmm0      #  13    0x603100  8      OPC=movdqa_xmm_m128  
  nop                              #  14    0x603108  1      OPC=nop              
  nop                              #  15    0x603109  1      OPC=nop              
  nop                              #  16    0x60310a  1      OPC=nop              
  nop                              #  17    0x60310b  1      OPC=nop              
  nop                              #  18    0x60310c  1      OPC=nop              
  nop                              #  19    0x60310d  1      OPC=nop              
  nop                              #  20    0x60310e  1      OPC=nop              
  nop                              #  21    0x60310f  1      OPC=nop              
.L_603110:                         #        0x603110  0      OPC=<label>          
  movdqa 0x601290(,%rcx,4), %xmm1  #  22    0x603110  9      OPC=movdqa_xmm_m128  
  movdqa 0x601280(,%rcx,4), %xmm2  #  23    0x603119  9      OPC=movdqa_xmm_m128  
  paddd %xmm0, %xmm2               #  24    0x603122  4      OPC=paddd_xmm_xmm    
  paddd %xmm0, %xmm1               #  25    0x603126  4      OPC=paddd_xmm_xmm    
  movdqa %xmm2, 0x601080(,%rcx,4)  #  26    0x60312a  9      OPC=movdqa_m128_xmm  
  movdqa %xmm1, 0x601090(,%rcx,4)  #  27    0x603133  9      OPC=movdqa_m128_xmm  
  addq $0x8, %rcx                  #  28    0x60313c  4      OPC=addq_r64_imm8    
  cmpq %rcx, %rsi                  #  29    0x603140  3      OPC=cmpq_r64_r64     
  jne .L_603110                    #  30    0x603143  2      OPC=jne_label        
  movq %rsi, %rcx                  #  31    0x603145  3      OPC=movq_r64_r64     
.L_603148:                         #        0x603148  0      OPC=<label>          
  cmpq %rcx, %rdx                  #  32    0x603148  3      OPC=cmpq_r64_r64     
  je .L_603167                     #  33    0x60314b  2      OPC=je_label         
  nop                              #  34    0x60314d  1      OPC=nop              
  nop                              #  35    0x60314e  1      OPC=nop              
  nop                              #  36    0x60314f  1      OPC=nop              
.L_603150:                         #        0x603150  0      OPC=<label>          
  movl 0x601280(,%rcx,4), %edx     #  37    0x603150  7      OPC=movl_r32_m32     
  incl %edx                        #  38    0x603157  2      OPC=incl_r32         
  movl %edx, 0x601080(,%rcx,4)     #  39    0x603159  7      OPC=movl_m32_r32     
  incq %rcx                        #  40    0x603160  3      OPC=incq_r64         
  cmpl %eax, %ecx                  #  41    0x603163  2      OPC=cmpl_r32_r32     
  jl .L_603150                     #  42    0x603165  2      OPC=jl_label         
.L_603167:                         #        0x603167  0      OPC=<label>          
  xorl %eax, %eax                  #  43    0x603167  2      OPC=xorl_r32_r32     
  retq                             #  44    0x603169  1      OPC=retq             
  nop                              #  45    0x60316a  1      OPC=nop              
  nop                              #  46    0x60316b  1      OPC=nop              
  nop                              #  47    0x60316c  1      OPC=nop              
  nop                              #  48    0x60316d  1      OPC=nop              
  nop                              #  49    0x60316e  1      OPC=nop              
  nop                              #  50    0x60316f  1      OPC=nop              
                                                                                  
.size s000, .-s000

