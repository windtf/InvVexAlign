  .text
  .globl vdotr
  .type vdotr, @function

#! file-offset 0x396b
#! rip-offset  0x60396b
#! capacity    64 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.vdotr:                       #        0x60396b  0      OPC=<label>         
  leal (,%rdi,8), %eax        #  1     0x60396b  7      OPC=leal_r32_m16    
  testl %eax, %eax            #  2     0x603972  2      OPC=testl_r32_r32   
  jle .L_6039a5               #  3     0x603974  2      OPC=jle_label       
  subl $0x1, %eax             #  4     0x603976  3      OPC=subl_r32_imm8   
  leaq 0x4(,%rax,4), %rsi     #  5     0x603979  8      OPC=leaq_r64_m16    
  movl $0x0, %edx             #  6     0x603981  5      OPC=movl_r32_imm32  
  movl $0x0, %eax             #  7     0x603986  5      OPC=movl_r32_imm32  
.L_60398b:                    #        0x60398b  0      OPC=<label>         
  movl 0x601080(%rdx), %ecx   #  8     0x60398b  6      OPC=movl_r32_m32    
  imull 0x601280(%rdx), %ecx  #  9     0x603991  7      OPC=imull_r32_m32   
  addl %ecx, %eax             #  10    0x603998  2      OPC=addl_r32_r32    
  addq $0x4, %rdx             #  11    0x60399a  4      OPC=addq_r64_imm8   
  cmpq %rsi, %rdx             #  12    0x60399e  3      OPC=cmpq_r64_r64    
  jne .L_60398b               #  13    0x6039a1  2      OPC=jne_label       
  nop                         #  14    0x6039a3  1      OPC=nop             
  retq                        #  15    0x6039a4  1      OPC=retq            
.L_6039a5:                    #        0x6039a5  0      OPC=<label>         
  movl $0x0, %eax             #  16    0x6039a5  5      OPC=movl_r32_imm32  
  retq                        #  17    0x6039aa  1      OPC=retq            
                                                                            
.size vdotr, .-vdotr

