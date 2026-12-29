  .text
  .globl s162
  .type s162, @function

#! file-offset 0x331d
#! rip-offset  0x60331d
#! capacity    72 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.s162:                        #        0x60331d  0      OPC=<label>         
  leal (,%rdi,8), %eax        #  1     0x60331d  7      OPC=leal_r32_m16    
  leal -0x1(%rax), %edx       #  2     0x603324  3      OPC=leal_r32_m16    
  testl %edx, %edx            #  3     0x603327  2      OPC=testl_r32_r32   
  jle .L_60335f               #  4     0x603329  2      OPC=jle_label       
  subl $0x2, %eax             #  5     0x60332b  3      OPC=subl_r32_imm8   
  movl %eax, %eax             #  6     0x60332e  2      OPC=movl_r32_r32    
  leaq 0x4(,%rax,4), %rcx     #  7     0x603330  8      OPC=leaq_r64_m16    
  movl $0x0, %eax             #  8     0x603338  5      OPC=movl_r32_imm32  
.L_60333d:                    #        0x60333d  0      OPC=<label>         
  movl 0x601280(%rax), %edx   #  9     0x60333d  6      OPC=movl_r32_m32    
  imull 0x601480(%rax), %edx  #  10    0x603343  7      OPC=imull_r32_m32   
  addl 0x601084(%rax), %edx   #  11    0x60334a  6      OPC=addl_r32_m32    
  movl %edx, 0x601080(%rax)   #  12    0x603350  6      OPC=movl_m32_r32    
  addq $0x4, %rax             #  13    0x603356  4      OPC=addq_r64_imm8   
  cmpq %rcx, %rax             #  14    0x60335a  3      OPC=cmpq_r64_r64    
  jne .L_60333d               #  15    0x60335d  2      OPC=jne_label       
.L_60335f:                    #        0x60335f  0      OPC=<label>         
  movl $0x0, %eax             #  16    0x60335f  5      OPC=movl_r32_imm32  
  retq                        #  17    0x603364  1      OPC=retq            
                                                                            
.size s162, .-s162

