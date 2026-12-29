  .text
  .globl s3251
  .type s3251, @function

#! file-offset 0x3576
#! rip-offset  0x603576
#! capacity    95 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.s3251:                       #        0x603576  0      OPC=<label>         
  leal (,%rdi,8), %eax        #  1     0x603576  7      OPC=leal_r32_m16    
  leal -0x1(%rax), %edx       #  2     0x60357d  3      OPC=leal_r32_m16    
  testl %edx, %edx            #  3     0x603580  2      OPC=testl_r32_r32   
  jle .L_6035cf               #  4     0x603582  2      OPC=jle_label       
  subl $0x2, %eax             #  5     0x603584  3      OPC=subl_r32_imm8   
  movl %eax, %eax             #  6     0x603587  2      OPC=movl_r32_r32    
  leaq 0x4(,%rax,4), %rsi     #  7     0x603589  8      OPC=leaq_r64_m16    
  movl $0x0, %eax             #  8     0x603591  5      OPC=movl_r32_imm32  
.L_603596:                    #        0x603596  0      OPC=<label>         
  movl 0x601480(%rax), %ecx   #  9     0x603596  6      OPC=movl_r32_m32    
  movl %ecx, %edx             #  10    0x60359c  2      OPC=movl_r32_r32    
  addl 0x601280(%rax), %edx   #  11    0x60359e  6      OPC=addl_r32_m32    
  movl %edx, 0x601084(%rax)   #  12    0x6035a4  6      OPC=movl_m32_r32    
  movl 0x601880(%rax), %edx   #  13    0x6035aa  6      OPC=movl_r32_m32    
  imull %edx, %ecx            #  14    0x6035b0  3      OPC=imull_r32_r32   
  movl %ecx, 0x601280(%rax)   #  15    0x6035b3  6      OPC=movl_m32_r32    
  imull 0x601080(%rax), %edx  #  16    0x6035b9  7      OPC=imull_r32_m32   
  movl %edx, 0x601680(%rax)   #  17    0x6035c0  6      OPC=movl_m32_r32    
  addq $0x4, %rax             #  18    0x6035c6  4      OPC=addq_r64_imm8   
  cmpq %rsi, %rax             #  19    0x6035ca  3      OPC=cmpq_r64_r64    
  jne .L_603596               #  20    0x6035cd  2      OPC=jne_label       
.L_6035cf:                    #        0x6035cf  0      OPC=<label>         
  movl $0x0, %eax             #  21    0x6035cf  5      OPC=movl_r32_imm32  
  retq                        #  22    0x6035d4  1      OPC=retq            
                                                                            
.size s3251, .-s3251

