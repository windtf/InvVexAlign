  .text
  .globl vtv
  .type vtv, @function

#! file-offset 0x3838
#! rip-offset  0x603838
#! capacity    61 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.vtv:                         #        0x603838  0      OPC=<label>         
  leal (,%rdi,8), %eax        #  1     0x603838  7      OPC=leal_r32_m16    
  testl %eax, %eax            #  2     0x60383f  2      OPC=testl_r32_r32   
  jle .L_60386f               #  3     0x603841  2      OPC=jle_label       
  subl $0x1, %eax             #  4     0x603843  3      OPC=subl_r32_imm8   
  leaq 0x4(,%rax,4), %rcx     #  5     0x603846  8      OPC=leaq_r64_m16    
  movl $0x0, %eax             #  6     0x60384e  5      OPC=movl_r32_imm32  
.L_603853:                    #        0x603853  0      OPC=<label>         
  movl 0x601080(%rax), %edx   #  7     0x603853  6      OPC=movl_r32_m32    
  imull 0x601280(%rax), %edx  #  8     0x603859  7      OPC=imull_r32_m32   
  movl %edx, 0x601080(%rax)   #  9     0x603860  6      OPC=movl_m32_r32    
  addq $0x4, %rax             #  10    0x603866  4      OPC=addq_r64_imm8   
  cmpq %rcx, %rax             #  11    0x60386a  3      OPC=cmpq_r64_r64    
  jne .L_603853               #  12    0x60386d  2      OPC=jne_label       
.L_60386f:                    #        0x60386f  0      OPC=<label>         
  movl $0x0, %eax             #  13    0x60386f  5      OPC=movl_r32_imm32  
  retq                        #  14    0x603874  1      OPC=retq            
                                                                            
.size vtv, .-vtv

