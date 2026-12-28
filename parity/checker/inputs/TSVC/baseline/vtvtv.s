  .text
  .globl vtvtv
  .type vtvtv, @function

#! file-offset 0x3927
#! rip-offset  0x603927
#! capacity    68 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.vtvtv:                       #        0x603927  0      OPC=<label>         
  leal (,%rdi,8), %eax        #  1     0x603927  7      OPC=leal_r32_m16    
  testl %eax, %eax            #  2     0x60392e  2      OPC=testl_r32_r32   
  jle .L_603965               #  3     0x603930  2      OPC=jle_label       
  subl $0x1, %eax             #  4     0x603932  3      OPC=subl_r32_imm8   
  leaq 0x4(,%rax,4), %rcx     #  5     0x603935  8      OPC=leaq_r64_m16    
  movl $0x0, %eax             #  6     0x60393d  5      OPC=movl_r32_imm32  
.L_603942:                    #        0x603942  0      OPC=<label>         
  movl 0x601280(%rax), %edx   #  7     0x603942  6      OPC=movl_r32_m32    
  imull 0x601480(%rax), %edx  #  8     0x603948  7      OPC=imull_r32_m32   
  imull 0x601080(%rax), %edx  #  9     0x60394f  7      OPC=imull_r32_m32   
  movl %edx, 0x601080(%rax)   #  10    0x603956  6      OPC=movl_m32_r32    
  addq $0x4, %rax             #  11    0x60395c  4      OPC=addq_r64_imm8   
  cmpq %rcx, %rax             #  12    0x603960  3      OPC=cmpq_r64_r64    
  jne .L_603942               #  13    0x603963  2      OPC=jne_label       
.L_603965:                    #        0x603965  0      OPC=<label>         
  movl $0x0, %eax             #  14    0x603965  5      OPC=movl_r32_imm32  
  retq                        #  15    0x60396a  1      OPC=retq            
                                                                            
.size vtvtv, .-vtvtv

