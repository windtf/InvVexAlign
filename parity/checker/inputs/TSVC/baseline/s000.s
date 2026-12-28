  .text
  .globl s000
  .type s000, @function

#! file-offset 0x3066
#! rip-offset  0x603066
#! capacity    57 bytes

# Text                       #  Line  RIP       Bytes  Opcode              
.s000:                       #        0x603066  0      OPC=<label>         
  leal (,%rdi,8), %eax       #  1     0x603066  7      OPC=leal_r32_m16    
  testl %eax, %eax           #  2     0x60306d  2      OPC=testl_r32_r32   
  jle .L_603099              #  3     0x60306f  2      OPC=jle_label       
  subl $0x1, %eax            #  4     0x603071  3      OPC=subl_r32_imm8   
  leaq 0x4(,%rax,4), %rcx    #  5     0x603074  8      OPC=leaq_r64_m16    
  movl $0x0, %eax            #  6     0x60307c  5      OPC=movl_r32_imm32  
.L_603081:                   #        0x603081  0      OPC=<label>         
  movl 0x601280(%rax), %esi  #  7     0x603081  6      OPC=movl_r32_m32    
  leal 0x1(%rsi), %edx       #  8     0x603087  3      OPC=leal_r32_m16    
  movl %edx, 0x601080(%rax)  #  9     0x60308a  6      OPC=movl_m32_r32    
  addq $0x4, %rax            #  10    0x603090  4      OPC=addq_r64_imm8   
  cmpq %rcx, %rax            #  11    0x603094  3      OPC=cmpq_r64_r64    
  jne .L_603081              #  12    0x603097  2      OPC=jne_label       
.L_603099:                   #        0x603099  0      OPC=<label>         
  movl $0x0, %eax            #  13    0x603099  5      OPC=movl_r32_imm32  
  retq                       #  14    0x60309e  1      OPC=retq            
                                                                           
.size s000, .-s000

