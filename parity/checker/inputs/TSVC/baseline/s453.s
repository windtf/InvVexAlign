  .text
  .globl s453
  .type s453, @function

#! file-offset 0x3a4f
#! rip-offset  0x603a4f
#! capacity    55 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.s453:                        #        0x603a4f  0      OPC=<label>         
  leal (,%rdi,8), %esi        #  1     0x603a4f  7      OPC=leal_r32_m16    
  testl %esi, %esi            #  2     0x603a56  2      OPC=testl_r32_r32   
  jle .L_603a80               #  3     0x603a58  2      OPC=jle_label       
  addl %esi, %esi             #  4     0x603a5a  2      OPC=addl_r32_r32    
  movl $0x0, %edx             #  5     0x603a5c  5      OPC=movl_r32_imm32  
  movl $0x0, %eax             #  6     0x603a61  5      OPC=movl_r32_imm32  
.L_603a66:                    #        0x603a66  0      OPC=<label>         
  addl $0x2, %eax             #  7     0x603a66  3      OPC=addl_r32_imm8   
  movl %eax, %ecx             #  8     0x603a69  2      OPC=movl_r32_r32    
  imull 0x601280(%rdx), %ecx  #  9     0x603a6b  7      OPC=imull_r32_m32   
  movl %ecx, 0x601080(%rdx)   #  10    0x603a72  6      OPC=movl_m32_r32    
  addq $0x4, %rdx             #  11    0x603a78  4      OPC=addq_r64_imm8   
  cmpl %esi, %eax             #  12    0x603a7c  2      OPC=cmpl_r32_r32    
  jne .L_603a66               #  13    0x603a7e  2      OPC=jne_label       
.L_603a80:                    #        0x603a80  0      OPC=<label>         
  movl $0x0, %eax             #  14    0x603a80  5      OPC=movl_r32_imm32  
  retq                        #  15    0x603a85  1      OPC=retq            
                                                                            
.size s453, .-s453

