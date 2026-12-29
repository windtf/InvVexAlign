  .text
  .globl s1112
  .type s1112, @function

#! file-offset 0x31be
#! rip-offset  0x6031be
#! capacity    45 bytes

# Text                          #  Line  RIP       Bytes  Opcode              
.s1112:                         #        0x6031be  0      OPC=<label>         
  leal -0x1(,%rdi,8), %eax      #  1     0x6031be  7      OPC=leal_r32_m16    
  testl %eax, %eax              #  2     0x6031c5  2      OPC=testl_r32_r32   
  js .L_6031e5                  #  3     0x6031c7  2      OPC=js_label        
.L_6031c9:                      #        0x6031c9  0      OPC=<label>         
  movslq %eax, %rcx             #  4     0x6031c9  3      OPC=movslq_r64_r32  
  movl 0x601280(,%rcx,4), %esi  #  5     0x6031cc  7      OPC=movl_r32_m32    
  leal 0x1(%rsi), %edx          #  6     0x6031d3  3      OPC=leal_r32_m16    
  movl %edx, 0x601080(,%rcx,4)  #  7     0x6031d6  7      OPC=movl_m32_r32    
  subl $0x1, %eax               #  8     0x6031dd  3      OPC=subl_r32_imm8   
  cmpl $0xffffffff, %eax        #  9     0x6031e0  3      OPC=cmpl_r32_imm8   
  jne .L_6031c9                 #  10    0x6031e3  2      OPC=jne_label       
.L_6031e5:                      #        0x6031e5  0      OPC=<label>         
  movl $0x0, %eax               #  11    0x6031e5  5      OPC=movl_r32_imm32  
  retq                          #  12    0x6031ea  1      OPC=retq            
                                                                              
.size s1112, .-s1112

