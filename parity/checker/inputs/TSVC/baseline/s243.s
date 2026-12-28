  .text
  .globl s243
  .type s243, @function

#! file-offset 0x3426
#! rip-offset  0x603426
#! capacity    102 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.s243:                        #        0x603426  0      OPC=<label>         
  leal (,%rdi,8), %eax        #  1     0x603426  7      OPC=leal_r32_m16    
  leal -0x1(%rax), %edx       #  2     0x60342d  3      OPC=leal_r32_m16    
  testl %edx, %edx            #  3     0x603430  2      OPC=testl_r32_r32   
  jle .L_603486               #  4     0x603432  2      OPC=jle_label       
  subl $0x2, %eax             #  5     0x603434  3      OPC=subl_r32_imm8   
  movl %eax, %eax             #  6     0x603437  2      OPC=movl_r32_r32    
  leaq 0x4(,%rax,4), %rdi     #  7     0x603439  8      OPC=leaq_r64_m16    
  movl $0x0, %eax             #  8     0x603441  5      OPC=movl_r32_imm32  
.L_603446:                    #        0x603446  0      OPC=<label>         
  movl 0x601680(%rax), %edx   #  9     0x603446  6      OPC=movl_r32_m32    
  movl %edx, %ecx             #  10    0x60344c  2      OPC=movl_r32_r32    
  imull 0x601480(%rax), %ecx  #  11    0x60344e  7      OPC=imull_r32_m32   
  movl %ecx, %esi             #  12    0x603455  2      OPC=movl_r32_r32    
  addl 0x601280(%rax), %esi   #  13    0x603457  6      OPC=addl_r32_m32    
  movl %edx, %ecx             #  14    0x60345d  2      OPC=movl_r32_r32    
  imull 0x601880(%rax), %ecx  #  15    0x60345f  7      OPC=imull_r32_m32   
  addl %esi, %ecx             #  16    0x603466  2      OPC=addl_r32_r32    
  movl %ecx, 0x601280(%rax)   #  17    0x603468  6      OPC=movl_m32_r32    
  imull 0x601084(%rax), %edx  #  18    0x60346e  7      OPC=imull_r32_m32   
  addl %ecx, %edx             #  19    0x603475  2      OPC=addl_r32_r32    
  movl %edx, 0x601080(%rax)   #  20    0x603477  6      OPC=movl_m32_r32    
  addq $0x4, %rax             #  21    0x60347d  4      OPC=addq_r64_imm8   
  cmpq %rdi, %rax             #  22    0x603481  3      OPC=cmpq_r64_r64    
  jne .L_603446               #  23    0x603484  2      OPC=jne_label       
.L_603486:                    #        0x603486  0      OPC=<label>         
  movl $0x0, %eax             #  24    0x603486  5      OPC=movl_r32_imm32  
  retq                        #  25    0x60348b  1      OPC=retq            
                                                                            
.size s243, .-s243

