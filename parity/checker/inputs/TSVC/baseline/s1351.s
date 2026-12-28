  .text
  .globl s1351
  .type s1351, @function

#! file-offset 0x373b
#! rip-offset  0x60373b
#! capacity    47 bytes

# Text                          #  Line  RIP       Bytes  Opcode              
.s1351:                         #        0x60373b  0      OPC=<label>         
  shll $0x3, %edi               #  1     0x60373b  3      OPC=shll_r32_imm8   
  testl %edi, %edi              #  2     0x60373e  2      OPC=testl_r32_r32   
  jle .L_603764                 #  3     0x603740  2      OPC=jle_label       
  movl $0x0, %eax               #  4     0x603742  5      OPC=movl_r32_imm32  
.L_603747:                      #        0x603747  0      OPC=<label>         
  movl 0x601480(,%rax,4), %edx  #  5     0x603747  7      OPC=movl_r32_m32    
  addl 0x601280(,%rax,4), %edx  #  6     0x60374e  7      OPC=addl_r32_m32    
  movl %edx, 0x601080(,%rax,4)  #  7     0x603755  7      OPC=movl_m32_r32    
  addq $0x1, %rax               #  8     0x60375c  4      OPC=addq_r64_imm8   
  cmpl %eax, %edi               #  9     0x603760  2      OPC=cmpl_r32_r32    
  jg .L_603747                  #  10    0x603762  2      OPC=jg_label        
.L_603764:                      #        0x603764  0      OPC=<label>         
  movl $0x0, %eax               #  11    0x603764  5      OPC=movl_r32_imm32  
  retq                          #  12    0x603769  1      OPC=retq            
                                                                              
.size s1351, .-s1351

