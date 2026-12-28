  .text
  .globl vtv
  .type vtv, @function

#! file-offset 0x41e0
#! rip-offset  0x6041e0
#! capacity    160 bytes

# Text                             #  Line  RIP       Bytes  Opcode               
.vtv:                              #        0x6041e0  0      OPC=<label>          
  testl %edi, %edi                 #  1     0x6041e0  2      OPC=testl_r32_r32    
  jle .L_60427d                    #  2     0x6041e2  6      OPC=jle_label_1      
  leal (,%rdi,8), %eax             #  3     0x6041e8  7      OPC=leal_r32_m16     
  leal -0x1(,%rdi,8), %ecx         #  4     0x6041ef  7      OPC=leal_r32_m16     
  incq %rcx                        #  5     0x6041f6  3      OPC=incq_r64         
  cmpl $0x1, %eax                  #  6     0x6041f9  3      OPC=cmpl_r32_imm8    
  movl $0x1, %edx                  #  7     0x6041fc  5      OPC=movl_r32_imm32   
  cmovgq %rcx, %rdx                #  8     0x604201  4      OPC=cmovgq_r64_r64   
  xorl %ecx, %ecx                  #  9     0x604205  2      OPC=xorl_r32_r32     
  movq %rdx, %rsi                  #  10    0x604207  3      OPC=movq_r64_r64     
  andq $0xfffffff8, %rsi           #  11    0x60420a  4      OPC=andq_r64_imm8    
  je .L_604258                     #  12    0x60420e  2      OPC=je_label         
.L_604210:                         #        0x604210  0      OPC=<label>          
  movdqa 0x601290(,%rcx,4), %xmm0  #  13    0x604210  9      OPC=movdqa_xmm_m128  
  movdqa 0x601080(,%rcx,4), %xmm1  #  14    0x604219  9      OPC=movdqa_xmm_m128  
  movdqa 0x601090(,%rcx,4), %xmm2  #  15    0x604222  9      OPC=movdqa_xmm_m128  
  pmulld 0x601280(,%rcx,4), %xmm1  #  16    0x60422b  10     OPC=pmulld_xmm_m128  
  pmulld %xmm0, %xmm2              #  17    0x604235  5      OPC=pmulld_xmm_xmm   
  movdqa %xmm1, 0x601080(,%rcx,4)  #  18    0x60423a  9      OPC=movdqa_m128_xmm  
  movdqa %xmm2, 0x601090(,%rcx,4)  #  19    0x604243  9      OPC=movdqa_m128_xmm  
  addq $0x8, %rcx                  #  20    0x60424c  4      OPC=addq_r64_imm8    
  cmpq %rcx, %rsi                  #  21    0x604250  3      OPC=cmpq_r64_r64     
  jne .L_604210                    #  22    0x604253  2      OPC=jne_label        
  movq %rsi, %rcx                  #  23    0x604255  3      OPC=movq_r64_r64     
.L_604258:                         #        0x604258  0      OPC=<label>          
  cmpq %rcx, %rdx                  #  24    0x604258  3      OPC=cmpq_r64_r64     
  je .L_60427d                     #  25    0x60425b  2      OPC=je_label         
  nop                              #  26    0x60425d  1      OPC=nop              
  nop                              #  27    0x60425e  1      OPC=nop              
  nop                              #  28    0x60425f  1      OPC=nop              
.L_604260:                         #        0x604260  0      OPC=<label>          
  movl 0x601080(,%rcx,4), %edx     #  29    0x604260  7      OPC=movl_r32_m32     
  imull 0x601280(,%rcx,4), %edx    #  30    0x604267  8      OPC=imull_r32_m32    
  movl %edx, 0x601080(,%rcx,4)     #  31    0x60426f  7      OPC=movl_m32_r32     
  incq %rcx                        #  32    0x604276  3      OPC=incq_r64         
  cmpl %eax, %ecx                  #  33    0x604279  2      OPC=cmpl_r32_r32     
  jl .L_604260                     #  34    0x60427b  2      OPC=jl_label         
.L_60427d:                         #        0x60427d  0      OPC=<label>          
  xorl %eax, %eax                  #  35    0x60427d  2      OPC=xorl_r32_r32     
  retq                             #  36    0x60427f  1      OPC=retq             
                                                                                  
.size vtv, .-vtv

