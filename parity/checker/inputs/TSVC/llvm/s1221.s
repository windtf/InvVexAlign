  .text
  .globl s1221
  .type s1221, @function

#! file-offset 0x3940
#! rip-offset  0x603940
#! capacity    128 bytes

# Text                             #  Line  RIP       Bytes  Opcode               
.s1221:                            #        0x603940  0      OPC=<label>          
  leal (,%rdi,8), %eax             #  1     0x603940  7      OPC=leal_r32_m16     
  cmpl $0x5, %eax                  #  2     0x603947  3      OPC=cmpl_r32_imm8    
  jl .L_6039bc                     #  3     0x60394a  2      OPC=jl_label         
  leal -0x5(,%rdi,8), %edx         #  4     0x60394c  7      OPC=leal_r32_m16     
  leal -0x4(,%rdi,8), %esi         #  5     0x603953  7      OPC=leal_r32_m16     
  xorl %edi, %edi                  #  6     0x60395a  2      OPC=xorl_r32_r32     
  testl %esi, %esi                 #  7     0x60395c  2      OPC=testl_r32_r32    
  movl $0x4, %ecx                  #  8     0x60395e  5      OPC=movl_r32_imm32   
  je .L_603994                     #  9     0x603963  2      OPC=je_label         
  leaq 0x4(%rsi), %rcx             #  10    0x603965  4      OPC=leaq_r64_m16     
  nop                              #  11    0x603969  1      OPC=nop              
  nop                              #  12    0x60396a  1      OPC=nop              
  nop                              #  13    0x60396b  1      OPC=nop              
  nop                              #  14    0x60396c  1      OPC=nop              
  nop                              #  15    0x60396d  1      OPC=nop              
  nop                              #  16    0x60396e  1      OPC=nop              
  nop                              #  17    0x60396f  1      OPC=nop              
.L_603970:                         #        0x603970  0      OPC=<label>          
  movdqa 0x601290(,%rdi,4), %xmm0  #  18    0x603970  9      OPC=movdqa_xmm_m128  
  paddd 0x601080(,%rdi,4), %xmm0   #  19    0x603979  9      OPC=paddd_xmm_m128   
  movdqa %xmm0, 0x601090(,%rdi,4)  #  20    0x603982  9      OPC=movdqa_m128_xmm  
  addq $0x4, %rdi                  #  21    0x60398b  4      OPC=addq_r64_imm8    
  cmpq %rdi, %rsi                  #  22    0x60398f  3      OPC=cmpq_r64_r64     
  jne .L_603970                    #  23    0x603992  2      OPC=jne_label        
.L_603994:                         #        0x603994  0      OPC=<label>          
  addq $0x5, %rdx                  #  24    0x603994  4      OPC=addq_r64_imm8    
  cmpq %rcx, %rdx                  #  25    0x603998  3      OPC=cmpq_r64_r64     
  je .L_6039bc                     #  26    0x60399b  2      OPC=je_label         
  nop                              #  27    0x60399d  1      OPC=nop              
  nop                              #  28    0x60399e  1      OPC=nop              
  nop                              #  29    0x60399f  1      OPC=nop              
.L_6039a0:                         #        0x6039a0  0      OPC=<label>          
  movl 0x601280(,%rcx,4), %edx     #  30    0x6039a0  7      OPC=movl_r32_m32     
  addl 0x601070(,%rcx,4), %edx     #  31    0x6039a7  7      OPC=addl_r32_m32     
  movl %edx, 0x601080(,%rcx,4)     #  32    0x6039ae  7      OPC=movl_m32_r32     
  incq %rcx                        #  33    0x6039b5  3      OPC=incq_r64         
  cmpl %ecx, %eax                  #  34    0x6039b8  2      OPC=cmpl_r32_r32     
  jne .L_6039a0                    #  35    0x6039ba  2      OPC=jne_label        
.L_6039bc:                         #        0x6039bc  0      OPC=<label>          
  xorl %eax, %eax                  #  36    0x6039bc  2      OPC=xorl_r32_r32     
  retq                             #  37    0x6039be  1      OPC=retq             
  nop                              #  38    0x6039bf  1      OPC=nop              
                                                                                  
.size s1221, .-s1221

