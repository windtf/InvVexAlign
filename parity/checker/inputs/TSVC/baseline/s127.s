  .text
  .globl s127
  .type s127, @function

#! file-offset 0x32c0
#! rip-offset  0x6032c0
#! capacity    93 bytes

# Text                              #  Line  RIP       Bytes  Opcode              
.s127:                              #        0x6032c0  0      OPC=<label>         
  leal (,%rdi,4), %eax              #  1     0x6032c0  7      OPC=leal_r32_m16    
  leal -0x1(%rax), %edx             #  2     0x6032c7  3      OPC=leal_r32_m16    
  testl %edx, %edx                  #  3     0x6032ca  2      OPC=testl_r32_r32   
  jle .L_603317                     #  4     0x6032cc  2      OPC=jle_label       
  subl $0x2, %eax                   #  5     0x6032ce  3      OPC=subl_r32_imm8   
  movl %eax, %eax                   #  6     0x6032d1  2      OPC=movl_r32_r32    
  leaq 0x4(,%rax,4), %rdi           #  7     0x6032d3  8      OPC=leaq_r64_m16    
  movl $0x0, %eax                   #  8     0x6032db  5      OPC=movl_r32_imm32  
.L_6032e0:                          #        0x6032e0  0      OPC=<label>         
  movl 0x601280(%rax), %esi         #  9     0x6032e0  6      OPC=movl_r32_m32    
  movl 0x601680(%rax), %edx         #  10    0x6032e6  6      OPC=movl_r32_m32    
  movl %edx, %ecx                   #  11    0x6032ec  2      OPC=movl_r32_r32    
  imull 0x601480(%rax), %ecx        #  12    0x6032ee  7      OPC=imull_r32_m32   
  addl %esi, %ecx                   #  13    0x6032f5  2      OPC=addl_r32_r32    
  movl %ecx, 0x601080(%rax,%rax,1)  #  14    0x6032f7  7      OPC=movl_m32_r32    
  imull 0x601880(%rax), %edx        #  15    0x6032fe  7      OPC=imull_r32_m32   
  addl %esi, %edx                   #  16    0x603305  2      OPC=addl_r32_r32    
  movl %edx, 0x601084(%rax,%rax,1)  #  17    0x603307  7      OPC=movl_m32_r32    
  addq $0x4, %rax                   #  18    0x60330e  4      OPC=addq_r64_imm8   
  cmpq %rdi, %rax                   #  19    0x603312  3      OPC=cmpq_r64_r64    
  jne .L_6032e0                     #  20    0x603315  2      OPC=jne_label       
.L_603317:                          #        0x603317  0      OPC=<label>         
  movl $0x0, %eax                   #  21    0x603317  5      OPC=movl_r32_imm32  
  retq                              #  22    0x60331c  1      OPC=retq            
                                                                                  
.size s127, .-s127

