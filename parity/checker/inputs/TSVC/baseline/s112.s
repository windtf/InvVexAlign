  .text
  .globl s112
  .type s112, @function

#! file-offset 0x313e
#! rip-offset  0x60313e
#! capacity    52 bytes

# Text                          #  Line  RIP       Bytes  Opcode              
.s112:                          #        0x60313e  0      OPC=<label>         
  leal -0x1(,%rdi,8), %eax      #  1     0x60313e  7      OPC=leal_r32_m16    
  testl %eax, %eax              #  2     0x603145  2      OPC=testl_r32_r32   
  jle .L_60316c                 #  3     0x603147  2      OPC=jle_label       
.L_603149:                      #        0x603149  0      OPC=<label>         
  leal -0x1(%rax), %edx         #  4     0x603149  3      OPC=leal_r32_m16    
  cltq                          #  5     0x60314c  2      OPC=cltq            
  movslq %edx, %rsi             #  6     0x60314e  3      OPC=movslq_r64_r32  
  movl 0x601280(,%rax,4), %ecx  #  7     0x603151  7      OPC=movl_r32_m32    
  addl 0x601080(,%rsi,4), %ecx  #  8     0x603158  7      OPC=addl_r32_m32    
  movl %ecx, 0x601080(,%rax,4)  #  9     0x60315f  7      OPC=movl_m32_r32    
  movl %edx, %eax               #  10    0x603166  2      OPC=movl_r32_r32    
  testl %edx, %edx              #  11    0x603168  2      OPC=testl_r32_r32   
  jne .L_603149                 #  12    0x60316a  2      OPC=jne_label       
.L_60316c:                      #        0x60316c  0      OPC=<label>         
  movl $0x0, %eax               #  13    0x60316c  5      OPC=movl_r32_imm32  
  retq                          #  14    0x603171  1      OPC=retq            
                                                                              
.size s112, .-s112

