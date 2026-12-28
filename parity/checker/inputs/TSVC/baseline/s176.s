  .text
  .globl s176
  .type s176, @function

#! file-offset 0x3abf
#! rip-offset  0x603abf
#! capacity    85 bytes

# Text                            #  Line  RIP       Bytes  Opcode              
.s176:                            #        0x603abf  0      OPC=<label>         
  testl %edi, %edi                #  1     0x603abf  2      OPC=testl_r32_r32   
  jle .L_603b0e                   #  2     0x603ac1  2      OPC=jle_label       
  movl $0x601480, %r9d            #  3     0x603ac3  6      OPC=movl_r32_imm32  
  leal -0x1(%rdi), %r8d           #  4     0x603ac9  4      OPC=leal_r32_m16    
  movl %edi, %r10d                #  5     0x603acd  3      OPC=movl_r32_r32    
  jmpq .L_603afd                  #  6     0x603ad0  2      OPC=jmpq_label      
.L_603ad2:                        #        0x603ad2  0      OPC=<label>         
  movslq %eax, %rcx               #  7     0x603ad2  3      OPC=movslq_r64_r32  
  movl %edi, %r11d                #  8     0x603ad5  3      OPC=movl_r32_r32    
  imull 0x601280(,%rcx,4), %r11d  #  9     0x603ad8  9      OPC=imull_r32_m32   
  addl %r11d, (%rdx)              #  10    0x603ae1  3      OPC=addl_m32_r32    
  addq $0x4, %rdx                 #  11    0x603ae4  4      OPC=addq_r64_imm8   
  addl $0x1, %eax                 #  12    0x603ae8  3      OPC=addl_r32_imm8   
  cmpl %esi, %eax                 #  13    0x603aeb  2      OPC=cmpl_r32_r32    
  jne .L_603ad2                   #  14    0x603aed  2      OPC=jne_label       
  addq $0x4, %r9                  #  15    0x603aef  4      OPC=addq_r64_imm8   
  subl $0x1, %r8d                 #  16    0x603af3  4      OPC=subl_r32_imm8   
  cmpl $0xffffffff, %r8d          #  17    0x603af7  4      OPC=cmpl_r32_imm8   
  je .L_603b0e                    #  18    0x603afb  2      OPC=je_label        
.L_603afd:                        #        0x603afd  0      OPC=<label>         
  movl (%r9), %edi                #  19    0x603afd  3      OPC=movl_r32_m32    
  movl $0x601080, %edx            #  20    0x603b00  5      OPC=movl_r32_imm32  
  leal (%r8,%r10,1), %esi         #  21    0x603b05  4      OPC=leal_r32_m16    
  movl %r8d, %eax                 #  22    0x603b09  3      OPC=movl_r32_r32    
  jmpq .L_603ad2                  #  23    0x603b0c  2      OPC=jmpq_label      
.L_603b0e:                        #        0x603b0e  0      OPC=<label>         
  movl $0x0, %eax                 #  24    0x603b0e  5      OPC=movl_r32_imm32  
  retq                            #  25    0x603b13  1      OPC=retq            
                                                                                
.size s176, .-s176

