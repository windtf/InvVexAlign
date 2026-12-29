  .text
  .globl s1351
  .type s1351, @function

#! file-offset 0x3ff0
#! rip-offset  0x603ff0
#! capacity    208 bytes

# Text                             #  Line  RIP       Bytes  Opcode               
.s1351:                            #        0x603ff0  0      OPC=<label>          
  testl %edi, %edi                 #  1     0x603ff0  2      OPC=testl_r32_r32    
  jle .L_6040b9                    #  2     0x603ff2  6      OPC=jle_label_1      
  leal (,%rdi,8), %r9d             #  3     0x603ff8  8      OPC=leal_r32_m16     
  leal -0x1(,%rdi,8), %eax         #  4     0x604000  7      OPC=leal_r32_m16     
  incq %rax                        #  5     0x604007  3      OPC=incq_r64         
  cmpl $0x1, %r9d                  #  6     0x60400a  4      OPC=cmpl_r32_imm8    
  movl $0x1, %r8d                  #  7     0x60400e  6      OPC=movl_r32_imm32   
  cmovgq %rax, %r8                 #  8     0x604014  4      OPC=cmovgq_r64_r64   
  xorl %ecx, %ecx                  #  9     0x604018  2      OPC=xorl_r32_r32     
  movq %r8, %rax                   #  10    0x60401a  3      OPC=movq_r64_r64     
  andq $0xfffffff8, %rax           #  11    0x60401d  4      OPC=andq_r64_imm8    
  movl $0x601480, %edx             #  12    0x604021  5      OPC=movl_r32_imm32   
  movl $0x601280, %esi             #  13    0x604026  5      OPC=movl_r32_imm32   
  movl $0x601080, %edi             #  14    0x60402b  5      OPC=movl_r32_imm32   
  je .L_604098                     #  15    0x604030  2      OPC=je_label         
  leaq 0x601480(,%rax,4), %rdx     #  16    0x604032  8      OPC=leaq_r64_m16     
  leaq 0x601280(,%rax,4), %rsi     #  17    0x60403a  8      OPC=leaq_r64_m16     
  leaq 0x601080(,%rax,4), %rdi     #  18    0x604042  8      OPC=leaq_r64_m16     
  nop                              #  19    0x60404a  1      OPC=nop              
  nop                              #  20    0x60404b  1      OPC=nop              
  nop                              #  21    0x60404c  1      OPC=nop              
  nop                              #  22    0x60404d  1      OPC=nop              
  nop                              #  23    0x60404e  1      OPC=nop              
  nop                              #  24    0x60404f  1      OPC=nop              
.L_604050:                         #        0x604050  0      OPC=<label>          
  movdqa 0x601290(,%rcx,4), %xmm0  #  25    0x604050  9      OPC=movdqa_xmm_m128  
  movdqa 0x601480(,%rcx,4), %xmm1  #  26    0x604059  9      OPC=movdqa_xmm_m128  
  movdqa 0x601490(,%rcx,4), %xmm2  #  27    0x604062  9      OPC=movdqa_xmm_m128  
  paddd 0x601280(,%rcx,4), %xmm1   #  28    0x60406b  9      OPC=paddd_xmm_m128   
  paddd %xmm0, %xmm2               #  29    0x604074  4      OPC=paddd_xmm_xmm    
  movdqa %xmm1, 0x601080(,%rcx,4)  #  30    0x604078  9      OPC=movdqa_m128_xmm  
  movdqa %xmm2, 0x601090(,%rcx,4)  #  31    0x604081  9      OPC=movdqa_m128_xmm  
  addq $0x8, %rcx                  #  32    0x60408a  4      OPC=addq_r64_imm8    
  cmpq %rcx, %rax                  #  33    0x60408e  3      OPC=cmpq_r64_r64     
  jne .L_604050                    #  34    0x604091  2      OPC=jne_label        
  movq %rax, %rcx                  #  35    0x604093  3      OPC=movq_r64_r64     
  jmpq .L_60409a                   #  36    0x604096  2      OPC=jmpq_label       
.L_604098:                         #        0x604098  0      OPC=<label>          
  xorl %eax, %eax                  #  37    0x604098  2      OPC=xorl_r32_r32     
.L_60409a:                         #        0x60409a  0      OPC=<label>          
  cmpq %rcx, %r8                   #  38    0x60409a  3      OPC=cmpq_r64_r64     
  je .L_6040b9                     #  39    0x60409d  2      OPC=je_label         
  nop                              #  40    0x60409f  1      OPC=nop              
.L_6040a0:                         #        0x6040a0  0      OPC=<label>          
  movl (%rdx), %ecx                #  41    0x6040a0  2      OPC=movl_r32_m32     
  addl (%rsi), %ecx                #  42    0x6040a2  2      OPC=addl_r32_m32     
  movl %ecx, (%rdi)                #  43    0x6040a4  2      OPC=movl_m32_r32     
  addq $0x4, %rdi                  #  44    0x6040a6  4      OPC=addq_r64_imm8    
  addq $0x4, %rsi                  #  45    0x6040aa  4      OPC=addq_r64_imm8    
  addq $0x4, %rdx                  #  46    0x6040ae  4      OPC=addq_r64_imm8    
  incl %eax                        #  47    0x6040b2  2      OPC=incl_r32         
  cmpl %r9d, %eax                  #  48    0x6040b4  3      OPC=cmpl_r32_r32     
  jl .L_6040a0                     #  49    0x6040b7  2      OPC=jl_label         
.L_6040b9:                         #        0x6040b9  0      OPC=<label>          
  xorl %eax, %eax                  #  50    0x6040b9  2      OPC=xorl_r32_r32     
  retq                             #  51    0x6040bb  1      OPC=retq             
  nop                              #  52    0x6040bc  1      OPC=nop              
  nop                              #  53    0x6040bd  1      OPC=nop              
  nop                              #  54    0x6040be  1      OPC=nop              
  nop                              #  55    0x6040bf  1      OPC=nop              
                                                                                  
.size s1351, .-s1351

