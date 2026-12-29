  .text
  .globl s1221
  .type s1221, @function

#! file-offset 0x33e9
#! rip-offset  0x6033e9
#! capacity    61 bytes

# Text                       #  Line  RIP       Bytes  Opcode              
.s1221:                      #        0x6033e9  0      OPC=<label>         
  leal (,%rdi,8), %eax       #  1     0x6033e9  7      OPC=leal_r32_m16    
  cmpl $0x4, %eax            #  2     0x6033f0  3      OPC=cmpl_r32_imm8   
  jle .L_603420              #  3     0x6033f3  2      OPC=jle_label       
  subl $0x5, %eax            #  4     0x6033f5  3      OPC=subl_r32_imm8   
  leaq 0x4(,%rax,4), %rcx    #  5     0x6033f8  8      OPC=leaq_r64_m16    
  movl $0x0, %eax            #  6     0x603400  5      OPC=movl_r32_imm32  
.L_603405:                   #        0x603405  0      OPC=<label>         
  movl 0x601290(%rax), %edx  #  7     0x603405  6      OPC=movl_r32_m32    
  addl 0x601080(%rax), %edx  #  8     0x60340b  6      OPC=addl_r32_m32    
  movl %edx, 0x601090(%rax)  #  9     0x603411  6      OPC=movl_m32_r32    
  addq $0x4, %rax            #  10    0x603417  4      OPC=addq_r64_imm8   
  cmpq %rcx, %rax            #  11    0x60341b  3      OPC=cmpq_r64_r64    
  jne .L_603405              #  12    0x60341e  2      OPC=jne_label       
.L_603420:                   #        0x603420  0      OPC=<label>         
  movl $0x0, %eax            #  13    0x603420  5      OPC=movl_r32_imm32  
  retq                       #  14    0x603425  1      OPC=retq            
                                                                           
.size s1221, .-s1221

