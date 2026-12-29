  .text
  .globl vpv
  .type vpv, @function

#! file-offset 0x3802
#! rip-offset  0x603802
#! capacity    54 bytes

# Text                       #  Line  RIP       Bytes  Opcode              
.vpv:                        #        0x603802  0      OPC=<label>         
  leal (,%rdi,8), %eax       #  1     0x603802  7      OPC=leal_r32_m16    
  testl %eax, %eax           #  2     0x603809  2      OPC=testl_r32_r32   
  jle .L_603832              #  3     0x60380b  2      OPC=jle_label       
  subl $0x1, %eax            #  4     0x60380d  3      OPC=subl_r32_imm8   
  leaq 0x4(,%rax,4), %rcx    #  5     0x603810  8      OPC=leaq_r64_m16    
  movl $0x0, %eax            #  6     0x603818  5      OPC=movl_r32_imm32  
.L_60381d:                   #        0x60381d  0      OPC=<label>         
  movl 0x601280(%rax), %edx  #  7     0x60381d  6      OPC=movl_r32_m32    
  addl %edx, 0x601080(%rax)  #  8     0x603823  6      OPC=addl_m32_r32    
  addq $0x4, %rax            #  9     0x603829  4      OPC=addq_r64_imm8   
  cmpq %rcx, %rax            #  10    0x60382d  3      OPC=cmpq_r64_r64    
  jne .L_60381d              #  11    0x603830  2      OPC=jne_label       
.L_603832:                   #        0x603832  0      OPC=<label>         
  movl $0x0, %eax            #  12    0x603832  5      OPC=movl_r32_imm32  
  retq                       #  13    0x603837  1      OPC=retq            
                                                                           
.size vpv, .-vpv

