  .text
  .globl vtvtv
  .type vtvtv, @function

#! file-offset 0x47d0
#! rip-offset  0x6047d0
#! capacity    80 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.vtvtv:                         #        0x6047d0  0      OPC=<label>          
  leal (,%rdi,8), %eax          #  1     0x6047d0  7      OPC=leal_r32_m16     
  testl %eax, %eax              #  2     0x6047d7  2      OPC=testl_r32_r32    
  jle .L_60481c                 #  3     0x6047d9  2      OPC=jle_label        
  subl $0x4, %eax               #  4     0x6047db  3      OPC=subl_r32_imm8    
  xorl %edx, %edx               #  5     0x6047de  2      OPC=xorl_r32_r32     
  shrl $0x2, %eax               #  6     0x6047e0  3      OPC=shrl_r32_imm8    
  leal 0x1(%rax), %ecx          #  7     0x6047e3  3      OPC=leal_r32_m16     
  xorl %eax, %eax               #  8     0x6047e6  2      OPC=xorl_r32_r32     
  nop                           #  9     0x6047e8  1      OPC=nop              
  nop                           #  10    0x6047e9  1      OPC=nop              
  nop                           #  11    0x6047ea  1      OPC=nop              
  nop                           #  12    0x6047eb  1      OPC=nop              
  nop                           #  13    0x6047ec  1      OPC=nop              
  nop                           #  14    0x6047ed  1      OPC=nop              
  nop                           #  15    0x6047ee  1      OPC=nop              
  nop                           #  16    0x6047ef  1      OPC=nop              
.L_6047f0:                      #        0x6047f0  0      OPC=<label>          
  movdqa 0x601280(%rax), %xmm0  #  17    0x6047f0  8      OPC=movdqa_xmm_m128  
  addl $0x1, %edx               #  18    0x6047f8  3      OPC=addl_r32_imm8    
  addq $0x10, %rax              #  19    0x6047fb  4      OPC=addq_r64_imm8    
  pmulld 0x601470(%rax), %xmm0  #  20    0x6047ff  9      OPC=pmulld_xmm_m128  
  pmulld 0x601070(%rax), %xmm0  #  21    0x604808  9      OPC=pmulld_xmm_m128  
  movaps %xmm0, 0x601070(%rax)  #  22    0x604811  7      OPC=movaps_m128_xmm  
  cmpl %ecx, %edx               #  23    0x604818  2      OPC=cmpl_r32_r32     
  jb .L_6047f0                  #  24    0x60481a  2      OPC=jb_label         
.L_60481c:                      #        0x60481c  0      OPC=<label>          
  xorl %eax, %eax               #  25    0x60481c  2      OPC=xorl_r32_r32     
  retq                          #  26    0x60481e  1      OPC=retq             
  nop                           #  27    0x60481f  1      OPC=nop              
                                                                               
.size vtvtv, .-vtvtv

