  .text
  .globl s121
  .type s121, @function

#! file-offset 0x3550
#! rip-offset  0x603550
#! capacity    176 bytes

# Text                             #  Line  RIP       Bytes  Opcode               
.s121:                             #        0x603550  0      OPC=<label>          
  leal -0x1(,%rdi,8), %eax         #  1     0x603550  7      OPC=leal_r32_m16     
  testl %eax, %eax                 #  2     0x603557  2      OPC=testl_r32_r32    
  jle .L_6035fd                    #  3     0x603559  6      OPC=jle_label_1      
  leal -0x2(,%rdi,8), %eax         #  4     0x60355f  7      OPC=leal_r32_m16     
  orq $0x1, %rax                   #  5     0x603566  4      OPC=orq_r64_imm8     
  xorl %edx, %edx                  #  6     0x60356a  2      OPC=xorl_r32_r32     
  movq %rax, %rcx                  #  7     0x60356c  3      OPC=movq_r64_r64     
  addq $0xfffffff9, %rcx           #  8     0x60356f  4      OPC=addq_r64_imm8    
  je .L_6035d2                     #  9     0x603573  2      OPC=je_label         
  leal -0x2(,%rdi,8), %edx         #  10    0x603575  7      OPC=leal_r32_m16     
  addq $0xfffffffa, %rdx           #  11    0x60357c  4      OPC=addq_r64_imm8    
  xorl %esi, %esi                  #  12    0x603580  2      OPC=xorl_r32_r32     
  nop                              #  13    0x603582  1      OPC=nop              
  nop                              #  14    0x603583  1      OPC=nop              
  nop                              #  15    0x603584  1      OPC=nop              
  nop                              #  16    0x603585  1      OPC=nop              
  nop                              #  17    0x603586  1      OPC=nop              
  nop                              #  18    0x603587  1      OPC=nop              
  nop                              #  19    0x603588  1      OPC=nop              
  nop                              #  20    0x603589  1      OPC=nop              
  nop                              #  21    0x60358a  1      OPC=nop              
  nop                              #  22    0x60358b  1      OPC=nop              
  nop                              #  23    0x60358c  1      OPC=nop              
  nop                              #  24    0x60358d  1      OPC=nop              
  nop                              #  25    0x60358e  1      OPC=nop              
  nop                              #  26    0x60358f  1      OPC=nop              
.L_603590:                         #        0x603590  0      OPC=<label>          
  movdqu 0x601084(,%rsi,4), %xmm0  #  27    0x603590  9      OPC=movdqu_xmm_m128  
  movdqu 0x601094(,%rsi,4), %xmm1  #  28    0x603599  9      OPC=movdqu_xmm_m128  
  paddd 0x601280(,%rsi,4), %xmm0   #  29    0x6035a2  9      OPC=paddd_xmm_m128   
  paddd 0x601290(,%rsi,4), %xmm1   #  30    0x6035ab  9      OPC=paddd_xmm_m128   
  movdqa %xmm0, 0x601080(,%rsi,4)  #  31    0x6035b4  9      OPC=movdqa_m128_xmm  
  movdqa %xmm1, 0x601090(,%rsi,4)  #  32    0x6035bd  9      OPC=movdqa_m128_xmm  
  addq $0x8, %rsi                  #  33    0x6035c6  4      OPC=addq_r64_imm8    
  cmpq %rsi, %rdx                  #  34    0x6035ca  3      OPC=cmpq_r64_r64     
  jne .L_603590                    #  35    0x6035cd  2      OPC=jne_label        
  movq %rcx, %rdx                  #  36    0x6035cf  3      OPC=movq_r64_r64     
.L_6035d2:                         #        0x6035d2  0      OPC=<label>          
  cmpq %rdx, %rax                  #  37    0x6035d2  3      OPC=cmpq_r64_r64     
  je .L_6035fd                     #  38    0x6035d5  2      OPC=je_label         
  leal -0x1(,%rdi,8), %eax         #  39    0x6035d7  7      OPC=leal_r32_m16     
  xchgw %ax, %ax                   #  40    0x6035de  2      OPC=xchgw_r16_ax     
.L_6035e0:                         #        0x6035e0  0      OPC=<label>          
  movl 0x601280(,%rdx,4), %ecx     #  41    0x6035e0  7      OPC=movl_r32_m32     
  addl 0x601084(,%rdx,4), %ecx     #  42    0x6035e7  7      OPC=addl_r32_m32     
  movl %ecx, 0x601080(,%rdx,4)     #  43    0x6035ee  7      OPC=movl_m32_r32     
  leaq 0x1(%rdx), %rdx             #  44    0x6035f5  4      OPC=leaq_r64_m16     
  cmpl %edx, %eax                  #  45    0x6035f9  2      OPC=cmpl_r32_r32     
  jne .L_6035e0                    #  46    0x6035fb  2      OPC=jne_label        
.L_6035fd:                         #        0x6035fd  0      OPC=<label>          
  xorl %eax, %eax                  #  47    0x6035fd  2      OPC=xorl_r32_r32     
  retq                             #  48    0x6035ff  1      OPC=retq             
                                                                                  
.size s121, .-s121

