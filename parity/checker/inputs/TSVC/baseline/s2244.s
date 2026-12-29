  .text
  .globl s2244
  .type s2244, @function

#! file-offset 0x348c
#! rip-offset  0x60348c
#! capacity    79 bytes

# Text                       #  Line  RIP       Bytes  Opcode              
.s2244:                      #        0x60348c  0      OPC=<label>         
  leal (,%rdi,8), %eax       #  1     0x60348c  7      OPC=leal_r32_m16    
  leal -0x1(%rax), %edx      #  2     0x603493  3      OPC=leal_r32_m16    
  testl %edx, %edx           #  3     0x603496  2      OPC=testl_r32_r32   
  jle .L_6034d5              #  4     0x603498  2      OPC=jle_label       
  subl $0x2, %eax            #  5     0x60349a  3      OPC=subl_r32_imm8   
  movl %eax, %eax            #  6     0x60349d  2      OPC=movl_r32_r32    
  leaq 0x4(,%rax,4), %rsi    #  7     0x60349f  8      OPC=leaq_r64_m16    
  movl $0x0, %eax            #  8     0x6034a7  5      OPC=movl_r32_imm32  
.L_6034ac:                   #        0x6034ac  0      OPC=<label>         
  movl 0x601280(%rax), %edx  #  9     0x6034ac  6      OPC=movl_r32_m32    
  movl %edx, %ecx            #  10    0x6034b2  2      OPC=movl_r32_r32    
  addl 0x601880(%rax), %ecx  #  11    0x6034b4  6      OPC=addl_r32_m32    
  movl %ecx, 0x601084(%rax)  #  12    0x6034ba  6      OPC=movl_m32_r32    
  addl 0x601480(%rax), %edx  #  13    0x6034c0  6      OPC=addl_r32_m32    
  movl %edx, 0x601080(%rax)  #  14    0x6034c6  6      OPC=movl_m32_r32    
  addq $0x4, %rax            #  15    0x6034cc  4      OPC=addq_r64_imm8   
  cmpq %rsi, %rax            #  16    0x6034d0  3      OPC=cmpq_r64_r64    
  jne .L_6034ac              #  17    0x6034d3  2      OPC=jne_label       
.L_6034d5:                   #        0x6034d5  0      OPC=<label>         
  movl $0x0, %eax            #  18    0x6034d5  5      OPC=movl_r32_imm32  
  retq                       #  19    0x6034da  1      OPC=retq            
                                                                           
.size s2244, .-s2244

