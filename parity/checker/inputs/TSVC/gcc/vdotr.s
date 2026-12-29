  .text
  .globl vdotr
  .type vdotr, @function

#! file-offset 0x4820
#! rip-offset  0x604820
#! capacity    112 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.vdotr:                         #        0x604820  0      OPC=<label>          
  leal (,%rdi,8), %eax          #  1     0x604820  7      OPC=leal_r32_m16     
  testl %eax, %eax              #  2     0x604827  2      OPC=testl_r32_r32    
  jle .L_60487f                 #  3     0x604829  2      OPC=jle_label        
  subl $0x4, %eax               #  4     0x60482b  3      OPC=subl_r32_imm8    
  pxor %xmm1, %xmm1             #  5     0x60482e  4      OPC=pxor_xmm_xmm     
  shrl $0x2, %eax               #  6     0x604832  3      OPC=shrl_r32_imm8    
  xorl %edx, %edx               #  7     0x604835  2      OPC=xorl_r32_r32     
  leal 0x1(%rax), %ecx          #  8     0x604837  3      OPC=leal_r32_m16     
  xorl %eax, %eax               #  9     0x60483a  2      OPC=xorl_r32_r32     
  nop                           #  10    0x60483c  1      OPC=nop              
  nop                           #  11    0x60483d  1      OPC=nop              
  nop                           #  12    0x60483e  1      OPC=nop              
  nop                           #  13    0x60483f  1      OPC=nop              
.L_604840:                      #        0x604840  0      OPC=<label>          
  movdqa 0x601080(%rax), %xmm0  #  14    0x604840  8      OPC=movdqa_xmm_m128  
  addl $0x1, %edx               #  15    0x604848  3      OPC=addl_r32_imm8    
  addq $0x10, %rax              #  16    0x60484b  4      OPC=addq_r64_imm8    
  pmulld 0x601270(%rax), %xmm0  #  17    0x60484f  9      OPC=pmulld_xmm_m128  
  cmpl %ecx, %edx               #  18    0x604858  2      OPC=cmpl_r32_r32     
  paddd %xmm0, %xmm1            #  19    0x60485a  4      OPC=paddd_xmm_xmm    
  jb .L_604840                  #  20    0x60485e  2      OPC=jb_label         
  movdqa %xmm1, %xmm0           #  21    0x604860  4      OPC=movdqa_xmm_xmm   
  psrldq $0x8, %xmm0            #  22    0x604864  5      OPC=psrldq_xmm_imm8  
  paddd %xmm0, %xmm1            #  23    0x604869  4      OPC=paddd_xmm_xmm    
  movdqa %xmm1, %xmm0           #  24    0x60486d  4      OPC=movdqa_xmm_xmm   
  psrldq $0x4, %xmm0            #  25    0x604871  5      OPC=psrldq_xmm_imm8  
  paddd %xmm0, %xmm1            #  26    0x604876  4      OPC=paddd_xmm_xmm    
  movd %xmm1, %eax              #  27    0x60487a  4      OPC=movd_r32_xmm     
  retq                          #  28    0x60487e  1      OPC=retq             
.L_60487f:                      #        0x60487f  0      OPC=<label>          
  xorl %eax, %eax               #  29    0x60487f  2      OPC=xorl_r32_r32     
  retq                          #  30    0x604881  1      OPC=retq             
  nop                           #  31    0x604882  1      OPC=nop              
  nop                           #  32    0x604883  1      OPC=nop              
  nop                           #  33    0x604884  1      OPC=nop              
  nop                           #  34    0x604885  1      OPC=nop              
  nop                           #  35    0x604886  1      OPC=nop              
  nop                           #  36    0x604887  1      OPC=nop              
  nop                           #  37    0x604888  1      OPC=nop              
  nop                           #  38    0x604889  1      OPC=nop              
  nop                           #  39    0x60488a  1      OPC=nop              
  nop                           #  40    0x60488b  1      OPC=nop              
  nop                           #  41    0x60488c  1      OPC=nop              
  nop                           #  42    0x60488d  1      OPC=nop              
  nop                           #  43    0x60488e  1      OPC=nop              
  nop                           #  44    0x60488f  1      OPC=nop              
                                                                               
.size vdotr, .-vdotr

