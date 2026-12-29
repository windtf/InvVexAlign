  .text
  .globl s3251
  .type s3251, @function

#! file-offset 0x3d90
#! rip-offset  0x603d90
#! capacity    96 bytes

# Text                          #  Line  RIP       Bytes  Opcode             
.s3251:                         #        0x603d90  0      OPC=<label>        
  leal -0x1(,%rdi,8), %eax      #  1     0x603d90  7      OPC=leal_r32_m16   
  testl %eax, %eax              #  2     0x603d97  2      OPC=testl_r32_r32  
  jle .L_603ded                 #  3     0x603d99  2      OPC=jle_label      
  movl -0x2d21(%rip), %ecx      #  4     0x603d9b  6      OPC=movl_r32_m32   
  leal -0x1(,%rdi,8), %r8d      #  5     0x603da1  8      OPC=leal_r32_m16   
  xorl %edx, %edx               #  6     0x603da9  2      OPC=xorl_r32_r32   
  nop                           #  7     0x603dab  1      OPC=nop            
  nop                           #  8     0x603dac  1      OPC=nop            
  nop                           #  9     0x603dad  1      OPC=nop            
  nop                           #  10    0x603dae  1      OPC=nop            
  nop                           #  11    0x603daf  1      OPC=nop            
.L_603db0:                      #        0x603db0  0      OPC=<label>        
  movl 0x601480(,%rdx,4), %esi  #  12    0x603db0  7      OPC=movl_r32_m32   
  movl 0x601280(,%rdx,4), %edi  #  13    0x603db7  7      OPC=movl_r32_m32   
  addl %esi, %edi               #  14    0x603dbe  2      OPC=addl_r32_r32   
  movl %edi, 0x601084(,%rdx,4)  #  15    0x603dc0  7      OPC=movl_m32_r32   
  movl 0x601880(,%rdx,4), %eax  #  16    0x603dc7  7      OPC=movl_r32_m32   
  imull %eax, %esi              #  17    0x603dce  3      OPC=imull_r32_r32  
  movl %esi, 0x601280(,%rdx,4)  #  18    0x603dd1  7      OPC=movl_m32_r32   
  imull %eax, %ecx              #  19    0x603dd8  3      OPC=imull_r32_r32  
  movl %ecx, 0x601680(,%rdx,4)  #  20    0x603ddb  7      OPC=movl_m32_r32   
  leaq 0x1(%rdx), %rdx          #  21    0x603de2  4      OPC=leaq_r64_m16   
  cmpl %edx, %r8d               #  22    0x603de6  3      OPC=cmpl_r32_r32   
  movl %edi, %ecx               #  23    0x603de9  2      OPC=movl_r32_r32   
  jne .L_603db0                 #  24    0x603deb  2      OPC=jne_label      
.L_603ded:                      #        0x603ded  0      OPC=<label>        
  xorl %eax, %eax               #  25    0x603ded  2      OPC=xorl_r32_r32   
  retq                          #  26    0x603def  1      OPC=retq           
                                                                             
.size s3251, .-s3251

