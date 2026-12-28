  .text
  .globl vtv
  .type vtv, @function

#! file-offset 0x4680
#! rip-offset  0x604680
#! capacity    80 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.vtv:                           #        0x604680  0      OPC=<label>          
  leal (,%rdi,8), %eax          #  1     0x604680  7      OPC=leal_r32_m16     
  testl %eax, %eax              #  2     0x604687  2      OPC=testl_r32_r32    
  jle .L_6046c3                 #  3     0x604689  2      OPC=jle_label        
  subl $0x4, %eax               #  4     0x60468b  3      OPC=subl_r32_imm8    
  xorl %edx, %edx               #  5     0x60468e  2      OPC=xorl_r32_r32     
  shrl $0x2, %eax               #  6     0x604690  3      OPC=shrl_r32_imm8    
  leal 0x1(%rax), %ecx          #  7     0x604693  3      OPC=leal_r32_m16     
  xorl %eax, %eax               #  8     0x604696  2      OPC=xorl_r32_r32     
  nop                           #  9     0x604698  1      OPC=nop              
  nop                           #  10    0x604699  1      OPC=nop              
  nop                           #  11    0x60469a  1      OPC=nop              
  nop                           #  12    0x60469b  1      OPC=nop              
  nop                           #  13    0x60469c  1      OPC=nop              
  nop                           #  14    0x60469d  1      OPC=nop              
  nop                           #  15    0x60469e  1      OPC=nop              
  nop                           #  16    0x60469f  1      OPC=nop              
.L_6046a0:                      #        0x6046a0  0      OPC=<label>          
  movdqa 0x601080(%rax), %xmm0  #  17    0x6046a0  8      OPC=movdqa_xmm_m128  
  addl $0x1, %edx               #  18    0x6046a8  3      OPC=addl_r32_imm8    
  addq $0x10, %rax              #  19    0x6046ab  4      OPC=addq_r64_imm8    
  pmulld 0x601270(%rax), %xmm0  #  20    0x6046af  9      OPC=pmulld_xmm_m128  
  movaps %xmm0, 0x601070(%rax)  #  21    0x6046b8  7      OPC=movaps_m128_xmm  
  cmpl %edx, %ecx               #  22    0x6046bf  2      OPC=cmpl_r32_r32     
  ja .L_6046a0                  #  23    0x6046c1  2      OPC=ja_label         
.L_6046c3:                      #        0x6046c3  0      OPC=<label>          
  xorl %eax, %eax               #  24    0x6046c3  2      OPC=xorl_r32_r32     
  retq                          #  25    0x6046c5  1      OPC=retq             
  nop                           #  26    0x6046c6  1      OPC=nop              
  nop                           #  27    0x6046c7  1      OPC=nop              
  nop                           #  28    0x6046c8  1      OPC=nop              
  nop                           #  29    0x6046c9  1      OPC=nop              
  nop                           #  30    0x6046ca  1      OPC=nop              
  nop                           #  31    0x6046cb  1      OPC=nop              
  nop                           #  32    0x6046cc  1      OPC=nop              
  nop                           #  33    0x6046cd  1      OPC=nop              
  nop                           #  34    0x6046ce  1      OPC=nop              
  nop                           #  35    0x6046cf  1      OPC=nop              
                                                                               
.size vtv, .-vtv

