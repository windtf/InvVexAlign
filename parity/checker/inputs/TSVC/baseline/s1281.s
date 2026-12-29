  .text
  .globl s1281
  .type s1281, @function

#! file-offset 0x35d5
#! rip-offset  0x6035d5
#! capacity    93 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.s1281:                       #        0x6035d5  0      OPC=<label>         
  leal (,%rdi,8), %eax        #  1     0x6035d5  7      OPC=leal_r32_m16    
  testl %eax, %eax            #  2     0x6035dc  2      OPC=testl_r32_r32   
  jle .L_60362c               #  3     0x6035de  2      OPC=jle_label       
  subl $0x1, %eax             #  4     0x6035e0  3      OPC=subl_r32_imm8   
  leaq 0x4(,%rax,4), %rsi     #  5     0x6035e3  8      OPC=leaq_r64_m16    
  movl $0x0, %eax             #  6     0x6035eb  5      OPC=movl_r32_imm32  
.L_6035f0:                    #        0x6035f0  0      OPC=<label>         
  movl 0x601280(%rax), %edx   #  7     0x6035f0  6      OPC=movl_r32_m32    
  movl %edx, %ecx             #  8     0x6035f6  2      OPC=movl_r32_r32    
  imull 0x601480(%rax), %ecx  #  9     0x6035f8  7      OPC=imull_r32_m32   
  movl 0x601080(%rax), %edx   #  10    0x6035ff  6      OPC=movl_r32_m32    
  imull 0x601680(%rax), %edx  #  11    0x603605  7      OPC=imull_r32_m32   
  addl %ecx, %edx             #  12    0x60360c  2      OPC=addl_r32_r32    
  addl 0x601880(%rax), %edx   #  13    0x60360e  6      OPC=addl_r32_m32    
  leal -0x1(%rdx), %ecx       #  14    0x603614  3      OPC=leal_r32_m16    
  movl %ecx, 0x601080(%rax)   #  15    0x603617  6      OPC=movl_m32_r32    
  movl %edx, 0x601280(%rax)   #  16    0x60361d  6      OPC=movl_m32_r32    
  addq $0x4, %rax             #  17    0x603623  4      OPC=addq_r64_imm8   
  cmpq %rsi, %rax             #  18    0x603627  3      OPC=cmpq_r64_r64    
  jne .L_6035f0               #  19    0x60362a  2      OPC=jne_label       
.L_60362c:                    #        0x60362c  0      OPC=<label>         
  movl $0x0, %eax             #  20    0x60362c  5      OPC=movl_r32_imm32  
  retq                        #  21    0x603631  1      OPC=retq            
                                                                            
.size s1281, .-s1281

