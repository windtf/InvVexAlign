  .text
  .globl vpvts
  .type vpvts, @function

#! file-offset 0x38b2
#! rip-offset  0x6038b2
#! capacity    57 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.vpvts:                       #        0x6038b2  0      OPC=<label>         
  leal (,%rdi,8), %eax        #  1     0x6038b2  7      OPC=leal_r32_m16    
  testl %eax, %eax            #  2     0x6038b9  2      OPC=testl_r32_r32   
  jle .L_6038e5               #  3     0x6038bb  2      OPC=jle_label       
  subl $0x1, %eax             #  4     0x6038bd  3      OPC=subl_r32_imm8   
  leaq 0x4(,%rax,4), %rcx     #  5     0x6038c0  8      OPC=leaq_r64_m16    
  movl $0x0, %eax             #  6     0x6038c8  5      OPC=movl_r32_imm32  
.L_6038cd:                    #        0x6038cd  0      OPC=<label>         
  movl %esi, %edx             #  7     0x6038cd  2      OPC=movl_r32_r32    
  imull 0x601280(%rax), %edx  #  8     0x6038cf  7      OPC=imull_r32_m32   
  addl %edx, 0x601080(%rax)   #  9     0x6038d6  6      OPC=addl_m32_r32    
  addq $0x4, %rax             #  10    0x6038dc  4      OPC=addq_r64_imm8   
  cmpq %rcx, %rax             #  11    0x6038e0  3      OPC=cmpq_r64_r64    
  jne .L_6038cd               #  12    0x6038e3  2      OPC=jne_label       
.L_6038e5:                    #        0x6038e5  0      OPC=<label>         
  movl $0x0, %eax             #  13    0x6038e5  5      OPC=movl_r32_imm32  
  retq                        #  14    0x6038ea  1      OPC=retq            
                                                                            
.size vpvts, .-vpvts

