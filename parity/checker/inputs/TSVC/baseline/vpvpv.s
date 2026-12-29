  .text
  .globl vpvpv
  .type vpvpv, @function

#! file-offset 0x38eb
#! rip-offset  0x6038eb
#! capacity    60 bytes

# Text                       #  Line  RIP       Bytes  Opcode              
.vpvpv:                      #        0x6038eb  0      OPC=<label>         
  leal (,%rdi,8), %eax       #  1     0x6038eb  7      OPC=leal_r32_m16    
  testl %eax, %eax           #  2     0x6038f2  2      OPC=testl_r32_r32   
  jle .L_603921              #  3     0x6038f4  2      OPC=jle_label       
  subl $0x1, %eax            #  4     0x6038f6  3      OPC=subl_r32_imm8   
  leaq 0x4(,%rax,4), %rcx    #  5     0x6038f9  8      OPC=leaq_r64_m16    
  movl $0x0, %eax            #  6     0x603901  5      OPC=movl_r32_imm32  
.L_603906:                   #        0x603906  0      OPC=<label>         
  movl 0x601480(%rax), %edx  #  7     0x603906  6      OPC=movl_r32_m32    
  addl 0x601280(%rax), %edx  #  8     0x60390c  6      OPC=addl_r32_m32    
  addl %edx, 0x601080(%rax)  #  9     0x603912  6      OPC=addl_m32_r32    
  addq $0x4, %rax            #  10    0x603918  4      OPC=addq_r64_imm8   
  cmpq %rcx, %rax            #  11    0x60391c  3      OPC=cmpq_r64_r64    
  jne .L_603906              #  12    0x60391f  2      OPC=jne_label       
.L_603921:                   #        0x603921  0      OPC=<label>         
  movl $0x0, %eax            #  13    0x603921  5      OPC=movl_r32_imm32  
  retq                       #  14    0x603926  1      OPC=retq            
                                                                           
.size vpvpv, .-vpvpv

