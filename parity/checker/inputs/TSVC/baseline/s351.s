  .text
  .globl s351
  .type s351, @function

#! file-offset 0x36d8
#! rip-offset  0x6036d8
#! capacity    99 bytes

# Text                      #  Line  RIP       Bytes  Opcode              
.s351:                      #        0x6036d8  0      OPC=<label>         
  movl -0x225e(%rip), %ecx  #  1     0x6036d8  6      OPC=movl_r32_m32    
  leal -0x5(,%rdi,8), %r8d  #  2     0x6036de  8      OPC=leal_r32_m16    
  testl %r8d, %r8d          #  3     0x6036e6  3      OPC=testl_r32_r32   
  jle .L_603735             #  4     0x6036e9  2      OPC=jle_label       
  movl $0x601080, %eax      #  5     0x6036eb  5      OPC=movl_r32_imm32  
  movl $0x601280, %edx      #  6     0x6036f0  5      OPC=movl_r32_imm32  
  movl $0x0, %esi           #  7     0x6036f5  5      OPC=movl_r32_imm32  
.L_6036fa:                  #        0x6036fa  0      OPC=<label>         
  movl %ecx, %edi           #  8     0x6036fa  2      OPC=movl_r32_r32    
  imull (%rdx), %edi        #  9     0x6036fc  3      OPC=imull_r32_m32   
  addl %edi, (%rax)         #  10    0x6036ff  2      OPC=addl_m32_r32    
  movl %ecx, %edi           #  11    0x603701  2      OPC=movl_r32_r32    
  imull 0x4(%rdx), %edi     #  12    0x603703  4      OPC=imull_r32_m32   
  addl %edi, 0x4(%rax)      #  13    0x603707  3      OPC=addl_m32_r32    
  movl %ecx, %edi           #  14    0x60370a  2      OPC=movl_r32_r32    
  imull 0x8(%rdx), %edi     #  15    0x60370c  4      OPC=imull_r32_m32   
  addl %edi, 0x8(%rax)      #  16    0x603710  3      OPC=addl_m32_r32    
  movl %ecx, %edi           #  17    0x603713  2      OPC=movl_r32_r32    
  imull 0xc(%rdx), %edi     #  18    0x603715  4      OPC=imull_r32_m32   
  addl %edi, 0xc(%rax)      #  19    0x603719  3      OPC=addl_m32_r32    
  movl %ecx, %edi           #  20    0x60371c  2      OPC=movl_r32_r32    
  imull 0x10(%rdx), %edi    #  21    0x60371e  4      OPC=imull_r32_m32   
  addl %edi, 0x10(%rax)     #  22    0x603722  3      OPC=addl_m32_r32    
  addl $0x5, %esi           #  23    0x603725  3      OPC=addl_r32_imm8   
  addq $0x14, %rax          #  24    0x603728  4      OPC=addq_r64_imm8   
  addq $0x14, %rdx          #  25    0x60372c  4      OPC=addq_r64_imm8   
  cmpl %r8d, %esi           #  26    0x603730  3      OPC=cmpl_r32_r32    
  jl .L_6036fa              #  27    0x603733  2      OPC=jl_label        
.L_603735:                  #        0x603735  0      OPC=<label>         
  movl $0x0, %eax           #  28    0x603735  5      OPC=movl_r32_imm32  
  retq                      #  29    0x60373a  1      OPC=retq            
                                                                          
.size s351, .-s351

