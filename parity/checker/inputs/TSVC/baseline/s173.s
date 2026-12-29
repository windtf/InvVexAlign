  .text
  .globl s173
  .type s173, @function

#! file-offset 0x3365
#! rip-offset  0x603365
#! capacity    67 bytes

# Text                          #  Line  RIP       Bytes  Opcode              
.s173:                          #        0x603365  0      OPC=<label>         
  leal (,%rdi,4), %eax          #  1     0x603365  7      OPC=leal_r32_m16    
  testl %eax, %eax              #  2     0x60336c  2      OPC=testl_r32_r32   
  jle .L_6033a2                 #  3     0x60336e  2      OPC=jle_label       
  movl %eax, %edi               #  4     0x603370  2      OPC=movl_r32_r32    
  subl $0x1, %eax               #  5     0x603372  3      OPC=subl_r32_imm8   
  leaq 0x1(%rax), %rsi          #  6     0x603375  4      OPC=leaq_r64_m16    
  movl $0x0, %eax               #  7     0x603379  5      OPC=movl_r32_imm32  
.L_60337e:                      #        0x60337e  0      OPC=<label>         
  leal (%rdi,%rax,1), %edx      #  8     0x60337e  3      OPC=leal_r32_m16    
  movslq %edx, %rdx             #  9     0x603381  3      OPC=movslq_r64_r32  
  movl 0x601280(,%rax,4), %ecx  #  10    0x603384  7      OPC=movl_r32_m32    
  addl 0x601080(,%rax,4), %ecx  #  11    0x60338b  7      OPC=addl_r32_m32    
  movl %ecx, 0x601080(,%rdx,4)  #  12    0x603392  7      OPC=movl_m32_r32    
  addq $0x1, %rax               #  13    0x603399  4      OPC=addq_r64_imm8   
  cmpq %rsi, %rax               #  14    0x60339d  3      OPC=cmpq_r64_r64    
  jne .L_60337e                 #  15    0x6033a0  2      OPC=jne_label       
.L_6033a2:                      #        0x6033a2  0      OPC=<label>         
  movl $0x0, %eax               #  16    0x6033a2  5      OPC=movl_r32_imm32  
  retq                          #  17    0x6033a7  1      OPC=retq            
                                                                              
.size s173, .-s173

