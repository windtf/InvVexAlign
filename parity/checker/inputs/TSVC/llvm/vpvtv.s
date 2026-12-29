  .text
  .globl vpvtv
  .type vpvtv, @function

#! file-offset 0x4280
#! rip-offset  0x604280
#! capacity    176 bytes

# Text                             #  Line  RIP       Bytes  Opcode               
.vpvtv:                            #        0x604280  0      OPC=<label>          
  testl %edi, %edi                 #  1     0x604280  2      OPC=testl_r32_r32    
  jle .L_60432d                    #  2     0x604282  6      OPC=jle_label_1      
  leal (,%rdi,8), %eax             #  3     0x604288  7      OPC=leal_r32_m16     
  leal -0x1(,%rdi,8), %ecx         #  4     0x60428f  7      OPC=leal_r32_m16     
  incq %rcx                        #  5     0x604296  3      OPC=incq_r64         
  cmpl $0x1, %eax                  #  6     0x604299  3      OPC=cmpl_r32_imm8    
  movl $0x1, %edx                  #  7     0x60429c  5      OPC=movl_r32_imm32   
  cmovgq %rcx, %rdx                #  8     0x6042a1  4      OPC=cmovgq_r64_r64   
  xorl %ecx, %ecx                  #  9     0x6042a5  2      OPC=xorl_r32_r32     
  movq %rdx, %rsi                  #  10    0x6042a7  3      OPC=movq_r64_r64     
  andq $0xfffffff8, %rsi           #  11    0x6042aa  4      OPC=andq_r64_imm8    
  je .L_60430a                     #  12    0x6042ae  2      OPC=je_label         
.L_6042b0:                         #        0x6042b0  0      OPC=<label>          
  movdqa 0x601480(,%rcx,4), %xmm0  #  13    0x6042b0  9      OPC=movdqa_xmm_m128  
  movdqa 0x601490(,%rcx,4), %xmm1  #  14    0x6042b9  9      OPC=movdqa_xmm_m128  
  pmulld 0x601280(,%rcx,4), %xmm0  #  15    0x6042c2  10     OPC=pmulld_xmm_m128  
  pmulld 0x601290(,%rcx,4), %xmm1  #  16    0x6042cc  10     OPC=pmulld_xmm_m128  
  movdqa 0x601090(,%rcx,4), %xmm2  #  17    0x6042d6  9      OPC=movdqa_xmm_m128  
  paddd 0x601080(,%rcx,4), %xmm0   #  18    0x6042df  9      OPC=paddd_xmm_m128   
  paddd %xmm1, %xmm2               #  19    0x6042e8  4      OPC=paddd_xmm_xmm    
  movdqa %xmm0, 0x601080(,%rcx,4)  #  20    0x6042ec  9      OPC=movdqa_m128_xmm  
  movdqa %xmm2, 0x601090(,%rcx,4)  #  21    0x6042f5  9      OPC=movdqa_m128_xmm  
  addq $0x8, %rcx                  #  22    0x6042fe  4      OPC=addq_r64_imm8    
  cmpq %rcx, %rsi                  #  23    0x604302  3      OPC=cmpq_r64_r64     
  jne .L_6042b0                    #  24    0x604305  2      OPC=jne_label        
  movq %rsi, %rcx                  #  25    0x604307  3      OPC=movq_r64_r64     
.L_60430a:                         #        0x60430a  0      OPC=<label>          
  cmpq %rcx, %rdx                  #  26    0x60430a  3      OPC=cmpq_r64_r64     
  je .L_60432d                     #  27    0x60430d  2      OPC=je_label         
  nop                              #  28    0x60430f  1      OPC=nop              
.L_604310:                         #        0x604310  0      OPC=<label>          
  movl 0x601480(,%rcx,4), %edx     #  29    0x604310  7      OPC=movl_r32_m32     
  imull 0x601280(,%rcx,4), %edx    #  30    0x604317  8      OPC=imull_r32_m32    
  addl %edx, 0x601080(,%rcx,4)     #  31    0x60431f  7      OPC=addl_m32_r32     
  incq %rcx                        #  32    0x604326  3      OPC=incq_r64         
  cmpl %eax, %ecx                  #  33    0x604329  2      OPC=cmpl_r32_r32     
  jl .L_604310                     #  34    0x60432b  2      OPC=jl_label         
.L_60432d:                         #        0x60432d  0      OPC=<label>          
  xorl %eax, %eax                  #  35    0x60432d  2      OPC=xorl_r32_r32     
  retq                             #  36    0x60432f  1      OPC=retq             
                                                                                  
.size vpvtv, .-vpvtv

