  .text
  .globl vpv
  .type vpv, @function

#! file-offset 0x4140
#! rip-offset  0x604140
#! capacity    160 bytes

# Text                             #  Line  RIP       Bytes  Opcode               
.vpv:                              #        0x604140  0      OPC=<label>          
  testl %edi, %edi                 #  1     0x604140  2      OPC=testl_r32_r32    
  jle .L_6041d5                    #  2     0x604142  6      OPC=jle_label_1      
  leal (,%rdi,8), %eax             #  3     0x604148  7      OPC=leal_r32_m16     
  leal -0x1(,%rdi,8), %ecx         #  4     0x60414f  7      OPC=leal_r32_m16     
  incq %rcx                        #  5     0x604156  3      OPC=incq_r64         
  cmpl $0x1, %eax                  #  6     0x604159  3      OPC=cmpl_r32_imm8    
  movl $0x1, %edx                  #  7     0x60415c  5      OPC=movl_r32_imm32   
  cmovgq %rcx, %rdx                #  8     0x604161  4      OPC=cmovgq_r64_r64   
  xorl %ecx, %ecx                  #  9     0x604165  2      OPC=xorl_r32_r32     
  movq %rdx, %rsi                  #  10    0x604167  3      OPC=movq_r64_r64     
  andq $0xfffffff8, %rsi           #  11    0x60416a  4      OPC=andq_r64_imm8    
  je .L_6041b6                     #  12    0x60416e  2      OPC=je_label         
.L_604170:                         #        0x604170  0      OPC=<label>          
  movdqa 0x601290(,%rcx,4), %xmm0  #  13    0x604170  9      OPC=movdqa_xmm_m128  
  movdqa 0x601080(,%rcx,4), %xmm1  #  14    0x604179  9      OPC=movdqa_xmm_m128  
  movdqa 0x601090(,%rcx,4), %xmm2  #  15    0x604182  9      OPC=movdqa_xmm_m128  
  paddd 0x601280(,%rcx,4), %xmm1   #  16    0x60418b  9      OPC=paddd_xmm_m128   
  paddd %xmm0, %xmm2               #  17    0x604194  4      OPC=paddd_xmm_xmm    
  movdqa %xmm1, 0x601080(,%rcx,4)  #  18    0x604198  9      OPC=movdqa_m128_xmm  
  movdqa %xmm2, 0x601090(,%rcx,4)  #  19    0x6041a1  9      OPC=movdqa_m128_xmm  
  addq $0x8, %rcx                  #  20    0x6041aa  4      OPC=addq_r64_imm8    
  cmpq %rcx, %rsi                  #  21    0x6041ae  3      OPC=cmpq_r64_r64     
  jne .L_604170                    #  22    0x6041b1  2      OPC=jne_label        
  movq %rsi, %rcx                  #  23    0x6041b3  3      OPC=movq_r64_r64     
.L_6041b6:                         #        0x6041b6  0      OPC=<label>          
  cmpq %rcx, %rdx                  #  24    0x6041b6  3      OPC=cmpq_r64_r64     
  je .L_6041d5                     #  25    0x6041b9  2      OPC=je_label         
  nop                              #  26    0x6041bb  1      OPC=nop              
  nop                              #  27    0x6041bc  1      OPC=nop              
  nop                              #  28    0x6041bd  1      OPC=nop              
  nop                              #  29    0x6041be  1      OPC=nop              
  nop                              #  30    0x6041bf  1      OPC=nop              
.L_6041c0:                         #        0x6041c0  0      OPC=<label>          
  movl 0x601280(,%rcx,4), %edx     #  31    0x6041c0  7      OPC=movl_r32_m32     
  addl %edx, 0x601080(,%rcx,4)     #  32    0x6041c7  7      OPC=addl_m32_r32     
  incq %rcx                        #  33    0x6041ce  3      OPC=incq_r64         
  cmpl %eax, %ecx                  #  34    0x6041d1  2      OPC=cmpl_r32_r32     
  jl .L_6041c0                     #  35    0x6041d3  2      OPC=jl_label         
.L_6041d5:                         #        0x6041d5  0      OPC=<label>          
  xorl %eax, %eax                  #  36    0x6041d5  2      OPC=xorl_r32_r32     
  retq                             #  37    0x6041d7  1      OPC=retq             
  nop                              #  38    0x6041d8  1      OPC=nop              
  nop                              #  39    0x6041d9  1      OPC=nop              
  nop                              #  40    0x6041da  1      OPC=nop              
  nop                              #  41    0x6041db  1      OPC=nop              
  nop                              #  42    0x6041dc  1      OPC=nop              
  nop                              #  43    0x6041dd  1      OPC=nop              
  nop                              #  44    0x6041de  1      OPC=nop              
  nop                              #  45    0x6041df  1      OPC=nop              
                                                                                  
.size vpv, .-vpv

