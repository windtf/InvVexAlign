  .text
  .globl s351
  .type s351, @function

#! file-offset 0x3f90
#! rip-offset  0x603f90
#! capacity    96 bytes

# Text                             #  Line  RIP       Bytes  Opcode                   
.s351:                             #        0x603f90  0      OPC=<label>              
  leal -0x5(,%rdi,8), %eax         #  1     0x603f90  7      OPC=leal_r32_m16         
  xorl %ecx, %ecx                  #  2     0x603f97  2      OPC=xorl_r32_r32         
  testl %eax, %eax                 #  3     0x603f99  2      OPC=testl_r32_r32        
  jle .L_603fed                    #  4     0x603f9b  2      OPC=jle_label            
  movl -0x2b23(%rip), %edx         #  5     0x603f9d  6      OPC=movl_r32_m32         
  movd %edx, %xmm0                 #  6     0x603fa3  4      OPC=movd_xmm_r32         
  pshufd $0x0, %xmm0, %xmm0        #  7     0x603fa7  5      OPC=pshufd_xmm_xmm_imm8  
  nop                              #  8     0x603fac  1      OPC=nop                  
  nop                              #  9     0x603fad  1      OPC=nop                  
  nop                              #  10    0x603fae  1      OPC=nop                  
  nop                              #  11    0x603faf  1      OPC=nop                  
.L_603fb0:                         #        0x603fb0  0      OPC=<label>              
  movdqu 0x601280(,%rcx,4), %xmm1  #  12    0x603fb0  9      OPC=movdqu_xmm_m128      
  pmulld %xmm0, %xmm1              #  13    0x603fb9  5      OPC=pmulld_xmm_xmm       
  movdqu 0x601080(,%rcx,4), %xmm2  #  14    0x603fbe  9      OPC=movdqu_xmm_m128      
  paddd %xmm1, %xmm2               #  15    0x603fc7  4      OPC=paddd_xmm_xmm        
  movdqu %xmm2, 0x601080(,%rcx,4)  #  16    0x603fcb  9      OPC=movdqu_m128_xmm      
  movl 0x601290(,%rcx,4), %esi     #  17    0x603fd4  7      OPC=movl_r32_m32         
  imull %edx, %esi                 #  18    0x603fdb  3      OPC=imull_r32_r32        
  addl %esi, 0x601090(,%rcx,4)     #  19    0x603fde  7      OPC=addl_m32_r32         
  addq $0x5, %rcx                  #  20    0x603fe5  4      OPC=addq_r64_imm8        
  cmpl %eax, %ecx                  #  21    0x603fe9  2      OPC=cmpl_r32_r32         
  jl .L_603fb0                     #  22    0x603feb  2      OPC=jl_label             
.L_603fed:                         #        0x603fed  0      OPC=<label>              
  xorl %eax, %eax                  #  23    0x603fed  2      OPC=xorl_r32_r32         
  retq                             #  24    0x603fef  1      OPC=retq                 
                                                                                      
.size s351, .-s351

