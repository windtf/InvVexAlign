  .text
  .globl s453
  .type s453, @function

#! file-offset 0x4a90
#! rip-offset  0x604a90
#! capacity    96 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.s453:                          #        0x604a90  0      OPC=<label>          
  leal (,%rdi,8), %eax          #  1     0x604a90  7      OPC=leal_r32_m16     
  testl %eax, %eax              #  2     0x604a97  2      OPC=testl_r32_r32    
  jle .L_604ae7                 #  3     0x604a99  2      OPC=jle_label        
  subl $0x4, %eax               #  4     0x604a9b  3      OPC=subl_r32_imm8    
  movdqa -0x2fe6(%rip), %xmm3   #  5     0x604a9e  8      OPC=movdqa_xmm_m128  
  shrl $0x2, %eax               #  6     0x604aa6  3      OPC=shrl_r32_imm8    
  xorl %edx, %edx               #  7     0x604aa9  2      OPC=xorl_r32_r32     
  movdqa -0x3003(%rip), %xmm1   #  8     0x604aab  8      OPC=movdqa_xmm_m128  
  leal 0x1(%rax), %ecx          #  9     0x604ab3  3      OPC=leal_r32_m16     
  xorl %eax, %eax               #  10    0x604ab6  2      OPC=xorl_r32_r32     
  movdqa -0x2ff0(%rip), %xmm2   #  11    0x604ab8  8      OPC=movdqa_xmm_m128  
.L_604ac0:                      #        0x604ac0  0      OPC=<label>          
  movdqa %xmm1, %xmm0           #  12    0x604ac0  4      OPC=movdqa_xmm_xmm   
  addl $0x1, %edx               #  13    0x604ac4  3      OPC=addl_r32_imm8    
  addq $0x10, %rax              #  14    0x604ac7  4      OPC=addq_r64_imm8    
  paddd %xmm3, %xmm1            #  15    0x604acb  4      OPC=paddd_xmm_xmm    
  paddd %xmm2, %xmm0            #  16    0x604acf  4      OPC=paddd_xmm_xmm    
  pmulld 0x601270(%rax), %xmm0  #  17    0x604ad3  9      OPC=pmulld_xmm_m128  
  movaps %xmm0, 0x601070(%rax)  #  18    0x604adc  7      OPC=movaps_m128_xmm  
  cmpl %edx, %ecx               #  19    0x604ae3  2      OPC=cmpl_r32_r32     
  ja .L_604ac0                  #  20    0x604ae5  2      OPC=ja_label         
.L_604ae7:                      #        0x604ae7  0      OPC=<label>          
  xorl %eax, %eax               #  21    0x604ae7  2      OPC=xorl_r32_r32     
  retq                          #  22    0x604ae9  1      OPC=retq             
  nop                           #  23    0x604aea  1      OPC=nop              
  nop                           #  24    0x604aeb  1      OPC=nop              
  nop                           #  25    0x604aec  1      OPC=nop              
  nop                           #  26    0x604aed  1      OPC=nop              
  nop                           #  27    0x604aee  1      OPC=nop              
  nop                           #  28    0x604aef  1      OPC=nop              
                                                                               
.size s453, .-s453

