  .text
  .globl s251
  .type s251, @function

#! file-offset 0x3bd0
#! rip-offset  0x603bd0
#! capacity    208 bytes

# Text                             #  Line  RIP       Bytes  Opcode               
.s251:                             #        0x603bd0  0      OPC=<label>          
  testl %edi, %edi                 #  1     0x603bd0  2      OPC=testl_r32_r32    
  jle .L_603c97                    #  2     0x603bd2  6      OPC=jle_label_1      
  leal (,%rdi,8), %eax             #  3     0x603bd8  7      OPC=leal_r32_m16     
  leal -0x1(,%rdi,8), %ecx         #  4     0x603bdf  7      OPC=leal_r32_m16     
  incq %rcx                        #  5     0x603be6  3      OPC=incq_r64         
  cmpl $0x1, %eax                  #  6     0x603be9  3      OPC=cmpl_r32_imm8    
  movl $0x1, %edx                  #  7     0x603bec  5      OPC=movl_r32_imm32   
  cmovgq %rcx, %rdx                #  8     0x603bf1  4      OPC=cmovgq_r64_r64   
  xorl %ecx, %ecx                  #  9     0x603bf5  2      OPC=xorl_r32_r32     
  movq %rdx, %rsi                  #  10    0x603bf7  3      OPC=movq_r64_r64     
  andq $0xfffffff8, %rsi           #  11    0x603bfa  4      OPC=andq_r64_imm8    
  je .L_603c60                     #  12    0x603bfe  2      OPC=je_label         
.L_603c00:                         #        0x603c00  0      OPC=<label>          
  movdqa 0x601680(,%rcx,4), %xmm0  #  13    0x603c00  9      OPC=movdqa_xmm_m128  
  movdqa 0x601690(,%rcx,4), %xmm1  #  14    0x603c09  9      OPC=movdqa_xmm_m128  
  pmulld 0x601480(,%rcx,4), %xmm0  #  15    0x603c12  10     OPC=pmulld_xmm_m128  
  pmulld 0x601490(,%rcx,4), %xmm1  #  16    0x603c1c  10     OPC=pmulld_xmm_m128  
  paddd 0x601280(,%rcx,4), %xmm0   #  17    0x603c26  9      OPC=paddd_xmm_m128   
  paddd 0x601290(,%rcx,4), %xmm1   #  18    0x603c2f  9      OPC=paddd_xmm_m128   
  pmulld %xmm0, %xmm0              #  19    0x603c38  5      OPC=pmulld_xmm_xmm   
  pmulld %xmm1, %xmm1              #  20    0x603c3d  5      OPC=pmulld_xmm_xmm   
  movdqa %xmm0, 0x601080(,%rcx,4)  #  21    0x603c42  9      OPC=movdqa_m128_xmm  
  movdqa %xmm1, 0x601090(,%rcx,4)  #  22    0x603c4b  9      OPC=movdqa_m128_xmm  
  addq $0x8, %rcx                  #  23    0x603c54  4      OPC=addq_r64_imm8    
  cmpq %rcx, %rsi                  #  24    0x603c58  3      OPC=cmpq_r64_r64     
  jne .L_603c00                    #  25    0x603c5b  2      OPC=jne_label        
  movq %rsi, %rcx                  #  26    0x603c5d  3      OPC=movq_r64_r64     
.L_603c60:                         #        0x603c60  0      OPC=<label>          
  cmpq %rcx, %rdx                  #  27    0x603c60  3      OPC=cmpq_r64_r64     
  je .L_603c97                     #  28    0x603c63  2      OPC=je_label         
  nop                              #  29    0x603c65  1      OPC=nop              
  nop                              #  30    0x603c66  1      OPC=nop              
  nop                              #  31    0x603c67  1      OPC=nop              
  nop                              #  32    0x603c68  1      OPC=nop              
  nop                              #  33    0x603c69  1      OPC=nop              
  nop                              #  34    0x603c6a  1      OPC=nop              
  nop                              #  35    0x603c6b  1      OPC=nop              
  nop                              #  36    0x603c6c  1      OPC=nop              
  nop                              #  37    0x603c6d  1      OPC=nop              
  nop                              #  38    0x603c6e  1      OPC=nop              
  nop                              #  39    0x603c6f  1      OPC=nop              
.L_603c70:                         #        0x603c70  0      OPC=<label>          
  movl 0x601680(,%rcx,4), %edx     #  40    0x603c70  7      OPC=movl_r32_m32     
  imull 0x601480(,%rcx,4), %edx    #  41    0x603c77  8      OPC=imull_r32_m32    
  addl 0x601280(,%rcx,4), %edx     #  42    0x603c7f  7      OPC=addl_r32_m32     
  imull %edx, %edx                 #  43    0x603c86  3      OPC=imull_r32_r32    
  movl %edx, 0x601080(,%rcx,4)     #  44    0x603c89  7      OPC=movl_m32_r32     
  incq %rcx                        #  45    0x603c90  3      OPC=incq_r64         
  cmpl %eax, %ecx                  #  46    0x603c93  2      OPC=cmpl_r32_r32     
  jl .L_603c70                     #  47    0x603c95  2      OPC=jl_label         
.L_603c97:                         #        0x603c97  0      OPC=<label>          
  xorl %eax, %eax                  #  48    0x603c97  2      OPC=xorl_r32_r32     
  retq                             #  49    0x603c99  1      OPC=retq             
  nop                              #  50    0x603c9a  1      OPC=nop              
  nop                              #  51    0x603c9b  1      OPC=nop              
  nop                              #  52    0x603c9c  1      OPC=nop              
  nop                              #  53    0x603c9d  1      OPC=nop              
  nop                              #  54    0x603c9e  1      OPC=nop              
  nop                              #  55    0x603c9f  1      OPC=nop              
                                                                                  
.size s251, .-s251

