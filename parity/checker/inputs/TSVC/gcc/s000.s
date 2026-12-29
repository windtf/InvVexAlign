  .text
  .globl s000
  .type s000, @function

#! file-offset 0x30b0
#! rip-offset  0x6030b0
#! capacity    80 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.s000:                          #        0x6030b0  0      OPC=<label>          
  leal (,%rdi,8), %eax          #  1     0x6030b0  7      OPC=leal_r32_m16     
  testl %eax, %eax              #  2     0x6030b7  2      OPC=testl_r32_r32    
  jle .L_6030ee                 #  3     0x6030b9  2      OPC=jle_label        
  subl $0x4, %eax               #  4     0x6030bb  3      OPC=subl_r32_imm8    
  movdqa -0x1646(%rip), %xmm1   #  5     0x6030be  8      OPC=movdqa_xmm_m128  
  shrl $0x2, %eax               #  6     0x6030c6  3      OPC=shrl_r32_imm8    
  xorl %edx, %edx               #  7     0x6030c9  2      OPC=xorl_r32_r32     
  leal 0x1(%rax), %ecx          #  8     0x6030cb  3      OPC=leal_r32_m16     
  xorl %eax, %eax               #  9     0x6030ce  2      OPC=xorl_r32_r32     
.L_6030d0:                      #        0x6030d0  0      OPC=<label>          
  movdqa 0x601280(%rax), %xmm0  #  10    0x6030d0  8      OPC=movdqa_xmm_m128  
  addl $0x1, %edx               #  11    0x6030d8  3      OPC=addl_r32_imm8    
  addq $0x10, %rax              #  12    0x6030db  4      OPC=addq_r64_imm8    
  paddd %xmm1, %xmm0            #  13    0x6030df  4      OPC=paddd_xmm_xmm    
  movaps %xmm0, 0x601070(%rax)  #  14    0x6030e3  7      OPC=movaps_m128_xmm  
  cmpl %edx, %ecx               #  15    0x6030ea  2      OPC=cmpl_r32_r32     
  ja .L_6030d0                  #  16    0x6030ec  2      OPC=ja_label         
.L_6030ee:                      #        0x6030ee  0      OPC=<label>          
  xorl %eax, %eax               #  17    0x6030ee  2      OPC=xorl_r32_r32     
  retq                          #  18    0x6030f0  1      OPC=retq             
  nop                           #  19    0x6030f1  1      OPC=nop              
  nop                           #  20    0x6030f2  1      OPC=nop              
  nop                           #  21    0x6030f3  1      OPC=nop              
  nop                           #  22    0x6030f4  1      OPC=nop              
  nop                           #  23    0x6030f5  1      OPC=nop              
  nop                           #  24    0x6030f6  1      OPC=nop              
  nop                           #  25    0x6030f7  1      OPC=nop              
  nop                           #  26    0x6030f8  1      OPC=nop              
  nop                           #  27    0x6030f9  1      OPC=nop              
  nop                           #  28    0x6030fa  1      OPC=nop              
  nop                           #  29    0x6030fb  1      OPC=nop              
  nop                           #  30    0x6030fc  1      OPC=nop              
  nop                           #  31    0x6030fd  1      OPC=nop              
  nop                           #  32    0x6030fe  1      OPC=nop              
  nop                           #  33    0x6030ff  1      OPC=nop              
                                                                               
.size s000, .-s000

