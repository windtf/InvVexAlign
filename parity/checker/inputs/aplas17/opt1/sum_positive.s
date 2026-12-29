  .text
  .globl sum_positive
  .type sum_positive, @function

#! file-offset 0x536
#! rip-offset  0x400536
#! capacity    46 bytes

# Text                          #  Line  RIP       Bytes  Opcode              
.sum_positive:                  #        0x400536  0      OPC=<label>         
  testl %edi, %edi              #  1     0x400536  2      OPC=testl_r32_r32   
  jle .L_400562                 #  2     0x400538  2      OPC=jle_label       
  movl 0x200b40(%rip), %ecx     #  3     0x40053a  6      OPC=movl_r32_m32    
  movl $0x0, %eax               #  4     0x400540  5      OPC=movl_r32_imm32  
.L_400545:                      #        0x400545  0      OPC=<label>         
  movl 0x6010c0(,%rax,4), %edx  #  5     0x400545  7      OPC=movl_r32_m32    
  leal (%rcx,%rdx,1), %esi      #  6     0x40054c  3      OPC=leal_r32_m16    
  testl %edx, %edx              #  7     0x40054f  2      OPC=testl_r32_r32   
  cmovgl %esi, %ecx             #  8     0x400551  3      OPC=cmovgl_r32_r32  
  addq $0x1, %rax               #  9     0x400554  4      OPC=addq_r64_imm8   
  cmpl %eax, %edi               #  10    0x400558  2      OPC=cmpl_r32_r32    
  jg .L_400545                  #  11    0x40055a  2      OPC=jg_label        
  movl %ecx, 0x200b1e(%rip)     #  12    0x40055c  6      OPC=movl_m32_r32    
.L_400562:                      #        0x400562  0      OPC=<label>         
  nop                           #  13    0x400562  1      OPC=nop             
  retq                          #  14    0x400563  1      OPC=retq            
                                                                              
.size sum_positive, .-sum_positive

