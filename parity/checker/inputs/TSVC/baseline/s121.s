  .text
  .globl s121
  .type s121, @function

#! file-offset 0x3240
#! rip-offset  0x603240
#! capacity    65 bytes

# Text                       #  Line  RIP       Bytes  Opcode              
.s121:                       #        0x603240  0      OPC=<label>         
  leal (,%rdi,8), %eax       #  1     0x603240  7      OPC=leal_r32_m16    
  leal -0x1(%rax), %edx      #  2     0x603247  3      OPC=leal_r32_m16    
  testl %edx, %edx           #  3     0x60324a  2      OPC=testl_r32_r32   
  jle .L_60327b              #  4     0x60324c  2      OPC=jle_label       
  subl $0x2, %eax            #  5     0x60324e  3      OPC=subl_r32_imm8   
  movl %eax, %eax            #  6     0x603251  2      OPC=movl_r32_r32    
  leaq 0x4(,%rax,4), %rcx    #  7     0x603253  8      OPC=leaq_r64_m16    
  movl $0x0, %eax            #  8     0x60325b  5      OPC=movl_r32_imm32  
.L_603260:                   #        0x603260  0      OPC=<label>         
  movl 0x601280(%rax), %edx  #  9     0x603260  6      OPC=movl_r32_m32    
  addl 0x601084(%rax), %edx  #  10    0x603266  6      OPC=addl_r32_m32    
  movl %edx, 0x601080(%rax)  #  11    0x60326c  6      OPC=movl_m32_r32    
  addq $0x4, %rax            #  12    0x603272  4      OPC=addq_r64_imm8   
  cmpq %rcx, %rax            #  13    0x603276  3      OPC=cmpq_r64_r64    
  jne .L_603260              #  14    0x603279  2      OPC=jne_label       
.L_60327b:                   #        0x60327b  0      OPC=<label>         
  movl $0x0, %eax            #  15    0x60327b  5      OPC=movl_r32_imm32  
  retq                       #  16    0x603280  1      OPC=retq            
                                                                           
.size s121, .-s121

