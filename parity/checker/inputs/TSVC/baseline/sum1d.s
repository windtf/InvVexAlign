  .text
  .globl sum1d
  .type sum1d, @function

#! file-offset 0x3033
#! rip-offset  0x603033
#! capacity    51 bytes

# Text                          #  Line  RIP       Bytes  Opcode              
.sum1d:                         #        0x603033  0      OPC=<label>         
  leal (,%rdi,8), %eax          #  1     0x603033  7      OPC=leal_r32_m16    
  testl %eax, %eax              #  2     0x60303a  2      OPC=testl_r32_r32   
  jle .L_603060                 #  3     0x60303c  2      OPC=jle_label       
  movl $0x601080, %edx          #  4     0x60303e  5      OPC=movl_r32_imm32  
  subl $0x1, %eax               #  5     0x603043  3      OPC=subl_r32_imm8   
  leaq 0x601084(,%rax,4), %rcx  #  6     0x603046  8      OPC=leaq_r64_m16    
  movl $0x0, %eax               #  7     0x60304e  5      OPC=movl_r32_imm32  
.L_603053:                      #        0x603053  0      OPC=<label>         
  addl (%rdx), %eax             #  8     0x603053  2      OPC=addl_r32_m32    
  addq $0x4, %rdx               #  9     0x603055  4      OPC=addq_r64_imm8   
  cmpq %rcx, %rdx               #  10    0x603059  3      OPC=cmpq_r64_r64    
  jne .L_603053                 #  11    0x60305c  2      OPC=jne_label       
  nop                           #  12    0x60305e  1      OPC=nop             
  retq                          #  13    0x60305f  1      OPC=retq            
.L_603060:                      #        0x603060  0      OPC=<label>         
  movl $0x0, %eax               #  14    0x603060  5      OPC=movl_r32_imm32  
  retq                          #  15    0x603065  1      OPC=retq            
                                                                              
.size sum1d, .-sum1d

