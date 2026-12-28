  .text
  .globl s1251
  .type s1251, @function

#! file-offset 0x3521
#! rip-offset  0x603521
#! capacity    85 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.s1251:                       #        0x603521  0      OPC=<label>         
  leal (,%rdi,8), %eax        #  1     0x603521  7      OPC=leal_r32_m16    
  testl %eax, %eax            #  2     0x603528  2      OPC=testl_r32_r32   
  jle .L_603570               #  3     0x60352a  2      OPC=jle_label       
  subl $0x1, %eax             #  4     0x60352c  3      OPC=subl_r32_imm8   
  leaq 0x4(,%rax,4), %rsi     #  5     0x60352f  8      OPC=leaq_r64_m16    
  movl $0x0, %eax             #  6     0x603537  5      OPC=movl_r32_imm32  
.L_60353c:                    #        0x60353c  0      OPC=<label>         
  movl 0x601480(%rax), %edx   #  7     0x60353c  6      OPC=movl_r32_m32    
  addl 0x601280(%rax), %edx   #  8     0x603542  6      OPC=addl_r32_m32    
  movl 0x601680(%rax), %ecx   #  9     0x603548  6      OPC=movl_r32_m32    
  addl 0x601080(%rax), %ecx   #  10    0x60354e  6      OPC=addl_r32_m32    
  movl %ecx, 0x601280(%rax)   #  11    0x603554  6      OPC=movl_m32_r32    
  imull 0x601880(%rax), %edx  #  12    0x60355a  7      OPC=imull_r32_m32   
  movl %edx, 0x601080(%rax)   #  13    0x603561  6      OPC=movl_m32_r32    
  addq $0x4, %rax             #  14    0x603567  4      OPC=addq_r64_imm8   
  cmpq %rsi, %rax             #  15    0x60356b  3      OPC=cmpq_r64_r64    
  jne .L_60353c               #  16    0x60356e  2      OPC=jne_label       
.L_603570:                    #        0x603570  0      OPC=<label>         
  movl $0x0, %eax             #  17    0x603570  5      OPC=movl_r32_imm32  
  retq                        #  18    0x603575  1      OPC=retq            
                                                                            
.size s1251, .-s1251

