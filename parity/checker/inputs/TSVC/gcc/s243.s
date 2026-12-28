  .text
  .globl s243
  .type s243, @function

#! file-offset 0x3c30
#! rip-offset  0x603c30
#! capacity    112 bytes

# Text                        #  Line  RIP       Bytes  Opcode             
.s243:                        #        0x603c30  0      OPC=<label>        
  leal (,%rdi,8), %eax        #  1     0x603c30  7      OPC=leal_r32_m16   
  cmpl $0x1, %eax             #  2     0x603c37  3      OPC=cmpl_r32_imm8  
  jle .L_603c90               #  3     0x603c3a  2      OPC=jle_label      
  subl $0x2, %eax             #  4     0x603c3c  3      OPC=subl_r32_imm8  
  leaq 0x4(,%rax,4), %rdi     #  5     0x603c3f  8      OPC=leaq_r64_m16   
  xorl %eax, %eax             #  6     0x603c47  2      OPC=xorl_r32_r32   
  nop                         #  7     0x603c49  1      OPC=nop            
  nop                         #  8     0x603c4a  1      OPC=nop            
  nop                         #  9     0x603c4b  1      OPC=nop            
  nop                         #  10    0x603c4c  1      OPC=nop            
  nop                         #  11    0x603c4d  1      OPC=nop            
  nop                         #  12    0x603c4e  1      OPC=nop            
  nop                         #  13    0x603c4f  1      OPC=nop            
.L_603c50:                    #        0x603c50  0      OPC=<label>        
  movl 0x601680(%rax), %edx   #  14    0x603c50  6      OPC=movl_r32_m32   
  movl 0x601480(%rax), %ecx   #  15    0x603c56  6      OPC=movl_r32_m32   
  addq $0x4, %rax             #  16    0x603c5c  4      OPC=addq_r64_imm8  
  movl 0x60127c(%rax), %esi   #  17    0x603c60  6      OPC=movl_r32_m32   
  imull %edx, %ecx            #  18    0x603c66  3      OPC=imull_r32_r32  
  addl %ecx, %esi             #  19    0x603c69  2      OPC=addl_r32_r32   
  movl 0x60187c(%rax), %ecx   #  20    0x603c6b  6      OPC=movl_r32_m32   
  imull %edx, %ecx            #  21    0x603c71  3      OPC=imull_r32_r32  
  imull 0x601080(%rax), %edx  #  22    0x603c74  7      OPC=imull_r32_m32  
  addl %esi, %ecx             #  23    0x603c7b  2      OPC=addl_r32_r32   
  movl %ecx, 0x60127c(%rax)   #  24    0x603c7d  6      OPC=movl_m32_r32   
  addl %ecx, %edx             #  25    0x603c83  2      OPC=addl_r32_r32   
  movl %edx, 0x60107c(%rax)   #  26    0x603c85  6      OPC=movl_m32_r32   
  cmpq %rdi, %rax             #  27    0x603c8b  3      OPC=cmpq_r64_r64   
  jne .L_603c50               #  28    0x603c8e  2      OPC=jne_label      
.L_603c90:                    #        0x603c90  0      OPC=<label>        
  xorl %eax, %eax             #  29    0x603c90  2      OPC=xorl_r32_r32   
  retq                        #  30    0x603c92  1      OPC=retq           
  nop                         #  31    0x603c93  1      OPC=nop            
  nop                         #  32    0x603c94  1      OPC=nop            
  nop                         #  33    0x603c95  1      OPC=nop            
  nop                         #  34    0x603c96  1      OPC=nop            
  nop                         #  35    0x603c97  1      OPC=nop            
  nop                         #  36    0x603c98  1      OPC=nop            
  nop                         #  37    0x603c99  1      OPC=nop            
  nop                         #  38    0x603c9a  1      OPC=nop            
  nop                         #  39    0x603c9b  1      OPC=nop            
  nop                         #  40    0x603c9c  1      OPC=nop            
  nop                         #  41    0x603c9d  1      OPC=nop            
  nop                         #  42    0x603c9e  1      OPC=nop            
  nop                         #  43    0x603c9f  1      OPC=nop            
                                                                           
.size s243, .-s243

