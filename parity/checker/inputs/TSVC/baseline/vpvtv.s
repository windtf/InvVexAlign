  .text
  .globl vpvtv
  .type vpvtv, @function

#! file-offset 0x3875
#! rip-offset  0x603875
#! capacity    61 bytes

# Text                        #  Line  RIP       Bytes  Opcode              
.vpvtv:                       #        0x603875  0      OPC=<label>         
  leal (,%rdi,8), %eax        #  1     0x603875  7      OPC=leal_r32_m16    
  testl %eax, %eax            #  2     0x60387c  2      OPC=testl_r32_r32   
  jle .L_6038ac               #  3     0x60387e  2      OPC=jle_label       
  subl $0x1, %eax             #  4     0x603880  3      OPC=subl_r32_imm8   
  leaq 0x4(,%rax,4), %rcx     #  5     0x603883  8      OPC=leaq_r64_m16    
  movl $0x0, %eax             #  6     0x60388b  5      OPC=movl_r32_imm32  
.L_603890:                    #        0x603890  0      OPC=<label>         
  movl 0x601280(%rax), %edx   #  7     0x603890  6      OPC=movl_r32_m32    
  imull 0x601480(%rax), %edx  #  8     0x603896  7      OPC=imull_r32_m32   
  addl %edx, 0x601080(%rax)   #  9     0x60389d  6      OPC=addl_m32_r32    
  addq $0x4, %rax             #  10    0x6038a3  4      OPC=addq_r64_imm8   
  cmpq %rcx, %rax             #  11    0x6038a7  3      OPC=cmpq_r64_r64    
  jne .L_603890               #  12    0x6038aa  2      OPC=jne_label       
.L_6038ac:                    #        0x6038ac  0      OPC=<label>         
  movl $0x0, %eax             #  13    0x6038ac  5      OPC=movl_r32_imm32  
  retq                        #  14    0x6038b1  1      OPC=retq            
                                                                            
.size vpvtv, .-vpvtv

