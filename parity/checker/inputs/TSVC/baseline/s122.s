  .text
  .globl s122
  .type s122, @function

#! file-offset 0x3281
#! rip-offset  0x603281
#! capacity    63 bytes

# Text                          #  Line  RIP       Bytes  Opcode              
.s122:                          #        0x603281  0      OPC=<label>         
  leal (,%rdi,8), %ecx          #  1     0x603281  7      OPC=leal_r32_m16    
  cmpl $0x1, %ecx               #  2     0x603288  3      OPC=cmpl_r32_imm8   
  jle .L_6032ba                 #  3     0x60328b  2      OPC=jle_label       
  movl $0x601084, %eax          #  4     0x60328d  5      OPC=movl_r32_imm32  
  leal -0x1(%rcx), %edx         #  5     0x603292  3      OPC=leal_r32_m16    
  subl $0x2, %ecx               #  6     0x603295  3      OPC=subl_r32_imm8   
  movl %ecx, %ecx               #  7     0x603298  2      OPC=movl_r32_r32    
  leaq 0x601088(,%rcx,4), %rsi  #  8     0x60329a  8      OPC=leaq_r64_m16    
.L_6032a2:                      #        0x6032a2  0      OPC=<label>         
  movslq %edx, %rcx             #  9     0x6032a2  3      OPC=movslq_r64_r32  
  movl 0x601280(,%rcx,4), %ecx  #  10    0x6032a5  7      OPC=movl_r32_m32    
  addl %ecx, (%rax)             #  11    0x6032ac  2      OPC=addl_m32_r32    
  addq $0x4, %rax               #  12    0x6032ae  4      OPC=addq_r64_imm8   
  subl $0x1, %edx               #  13    0x6032b2  3      OPC=subl_r32_imm8   
  cmpq %rsi, %rax               #  14    0x6032b5  3      OPC=cmpq_r64_r64    
  jne .L_6032a2                 #  15    0x6032b8  2      OPC=jne_label       
.L_6032ba:                      #        0x6032ba  0      OPC=<label>         
  movl $0x0, %eax               #  16    0x6032ba  5      OPC=movl_r32_imm32  
  retq                          #  17    0x6032bf  1      OPC=retq            
                                                                              
.size s122, .-s122

