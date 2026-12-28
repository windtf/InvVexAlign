  .text
  .globl vpv
  .type vpv, @function

#! file-offset 0x4630
#! rip-offset  0x604630
#! capacity    80 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.vpv:                           #        0x604630  0      OPC=<label>          
  leal (,%rdi,8), %eax          #  1     0x604630  7      OPC=leal_r32_m16     
  testl %eax, %eax              #  2     0x604637  2      OPC=testl_r32_r32    
  jle .L_604672                 #  3     0x604639  2      OPC=jle_label        
  subl $0x4, %eax               #  4     0x60463b  3      OPC=subl_r32_imm8    
  xorl %edx, %edx               #  5     0x60463e  2      OPC=xorl_r32_r32     
  shrl $0x2, %eax               #  6     0x604640  3      OPC=shrl_r32_imm8    
  leal 0x1(%rax), %ecx          #  7     0x604643  3      OPC=leal_r32_m16     
  xorl %eax, %eax               #  8     0x604646  2      OPC=xorl_r32_r32     
  nop                           #  9     0x604648  1      OPC=nop              
  nop                           #  10    0x604649  1      OPC=nop              
  nop                           #  11    0x60464a  1      OPC=nop              
  nop                           #  12    0x60464b  1      OPC=nop              
  nop                           #  13    0x60464c  1      OPC=nop              
  nop                           #  14    0x60464d  1      OPC=nop              
  nop                           #  15    0x60464e  1      OPC=nop              
  nop                           #  16    0x60464f  1      OPC=nop              
.L_604650:                      #        0x604650  0      OPC=<label>          
  movdqa 0x601080(%rax), %xmm0  #  17    0x604650  8      OPC=movdqa_xmm_m128  
  addl $0x1, %edx               #  18    0x604658  3      OPC=addl_r32_imm8    
  addq $0x10, %rax              #  19    0x60465b  4      OPC=addq_r64_imm8    
  paddd 0x601270(%rax), %xmm0   #  20    0x60465f  8      OPC=paddd_xmm_m128   
  movaps %xmm0, 0x601070(%rax)  #  21    0x604667  7      OPC=movaps_m128_xmm  
  cmpl %edx, %ecx               #  22    0x60466e  2      OPC=cmpl_r32_r32     
  ja .L_604650                  #  23    0x604670  2      OPC=ja_label         
.L_604672:                      #        0x604672  0      OPC=<label>          
  xorl %eax, %eax               #  24    0x604672  2      OPC=xorl_r32_r32     
  retq                          #  25    0x604674  1      OPC=retq             
  nop                           #  26    0x604675  1      OPC=nop              
  nop                           #  27    0x604676  1      OPC=nop              
  nop                           #  28    0x604677  1      OPC=nop              
  nop                           #  29    0x604678  1      OPC=nop              
  nop                           #  30    0x604679  1      OPC=nop              
  nop                           #  31    0x60467a  1      OPC=nop              
  nop                           #  32    0x60467b  1      OPC=nop              
  nop                           #  33    0x60467c  1      OPC=nop              
  nop                           #  34    0x60467d  1      OPC=nop              
  nop                           #  35    0x60467e  1      OPC=nop              
  nop                           #  36    0x60467f  1      OPC=nop              
                                                                               
.size vpv, .-vpv

