  .text
  .globl sum_positive
  .type sum_positive, @function

#! file-offset 0x536
#! rip-offset  0x400536
#! capacity    73 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.sum_positive:                #        0x400536  0      OPC=<label>         
  pushq %rbp                  #  1     0x400536  1      OPC=pushq_r64_1     
  movq %rsp, %rbp             #  2     0x400537  3      OPC=movq_r64_r64    
  movl %edi, -0x14(%rbp)      #  3     0x40053a  3      OPC=movl_m32_r32    
  movq $0x6010c0, -0x8(%rbp)  #  4     0x40053d  8      OPC=movq_m64_imm32  
  movl $0x0, -0xc(%rbp)       #  5     0x400545  7      OPC=movl_m32_imm32  
  jmpq .L_400575              #  6     0x40054c  2      OPC=jmpq_label      
.L_40054e:                    #        0x40054e  0      OPC=<label>         
  movq -0x8(%rbp), %rax       #  7     0x40054e  4      OPC=movq_r64_m64    
  movl (%rax), %eax           #  8     0x400552  2      OPC=movl_r32_m32    
  testl %eax, %eax            #  9     0x400554  2      OPC=testl_r32_r32   
  jle .L_40056c               #  10    0x400556  2      OPC=jle_label       
  movq -0x8(%rbp), %rax       #  11    0x400558  4      OPC=movq_r64_m64    
  movl (%rax), %edx           #  12    0x40055c  2      OPC=movl_r32_m32    
  movl 0x200b1c(%rip), %eax   #  13    0x40055e  6      OPC=movl_r32_m32    
  addl %edx, %eax             #  14    0x400564  2      OPC=addl_r32_r32    
  movl %eax, 0x200b14(%rip)   #  15    0x400566  6      OPC=movl_m32_r32    
.L_40056c:                    #        0x40056c  0      OPC=<label>         
  addl $0x1, -0xc(%rbp)       #  16    0x40056c  4      OPC=addl_m32_imm8   
  addq $0x4, -0x8(%rbp)       #  17    0x400570  5      OPC=addq_m64_imm8   
.L_400575:                    #        0x400575  0      OPC=<label>         
  movl -0xc(%rbp), %eax       #  18    0x400575  3      OPC=movl_r32_m32    
  cmpl -0x14(%rbp), %eax      #  19    0x400578  3      OPC=cmpl_r32_m32    
  jl .L_40054e                #  20    0x40057b  2      OPC=jl_label        
  popq %rbp                   #  21    0x40057d  1      OPC=popq_r64_1      
  retq                        #  22    0x40057e  1      OPC=retq            
                                                                            
.size sum_positive, .-sum_positive

