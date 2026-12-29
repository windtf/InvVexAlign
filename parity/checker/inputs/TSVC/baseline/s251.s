  .text
  .globl s251
  .type s251, @function

#! file-offset 0x34db
#! rip-offset  0x6034db
#! capacity    70 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.s251:                        #        0x6034db  0      OPC=<label>         
  leal (,%rdi,8), %eax        #  1     0x6034db  7      OPC=leal_r32_m16    
  testl %eax, %eax            #  2     0x6034e2  2      OPC=testl_r32_r32   
  jle .L_60351b               #  3     0x6034e4  2      OPC=jle_label       
  subl $0x1, %eax             #  4     0x6034e6  3      OPC=subl_r32_imm8   
  leaq 0x4(,%rax,4), %rcx     #  5     0x6034e9  8      OPC=leaq_r64_m16    
  movl $0x0, %edx             #  6     0x6034f1  5      OPC=movl_r32_imm32  
.L_6034f6:                    #        0x6034f6  0      OPC=<label>         
  movl 0x601480(%rdx), %eax   #  7     0x6034f6  6      OPC=movl_r32_m32    
  imull 0x601680(%rdx), %eax  #  8     0x6034fc  7      OPC=imull_r32_m32   
  addl 0x601280(%rdx), %eax   #  9     0x603503  6      OPC=addl_r32_m32    
  imull %eax, %eax            #  10    0x603509  3      OPC=imull_r32_r32   
  movl %eax, 0x601080(%rdx)   #  11    0x60350c  6      OPC=movl_m32_r32    
  addq $0x4, %rdx             #  12    0x603512  4      OPC=addq_r64_imm8   
  cmpq %rcx, %rdx             #  13    0x603516  3      OPC=cmpq_r64_r64    
  jne .L_6034f6               #  14    0x603519  2      OPC=jne_label       
.L_60351b:                    #        0x60351b  0      OPC=<label>         
  movl $0x0, %eax             #  15    0x60351b  5      OPC=movl_r32_imm32  
  retq                        #  16    0x603520  1      OPC=retq            
                                                                            
.size s251, .-s251

