  .text
  .globl s452
  .type s452, @function

#! file-offset 0x40c0
#! rip-offset  0x6040c0
#! capacity    80 bytes

# Text                                #  Line  RIP       Bytes  Opcode                 
.s452:                                #        0x6040c0  0      OPC=<label>            
  xorl %eax, %eax                     #  1     0x6040c0  2      OPC=xorl_r32_r32       
  testl %edi, %edi                    #  2     0x6040c2  2      OPC=testl_r32_r32      
  jle .L_604107                       #  3     0x6040c4  2      OPC=jle_label          
  shll $0x3, %edi                     #  4     0x6040c6  3      OPC=shll_r32_imm8      
  nop                                 #  5     0x6040c9  1      OPC=nop                
  nop                                 #  6     0x6040ca  1      OPC=nop                
  nop                                 #  7     0x6040cb  1      OPC=nop                
  nop                                 #  8     0x6040cc  1      OPC=nop                
  nop                                 #  9     0x6040cd  1      OPC=nop                
  nop                                 #  10    0x6040ce  1      OPC=nop                
  nop                                 #  11    0x6040cf  1      OPC=nop                
.L_6040d0:                            #        0x6040d0  0      OPC=<label>            
  cvtsi2ssl 0x601280(,%rax,4), %xmm0  #  12    0x6040d0  9      OPC=cvtsi2ssl_xmm_m32  
  cvtsi2ssl 0x601480(,%rax,4), %xmm1  #  13    0x6040d9  9      OPC=cvtsi2ssl_xmm_m32  
  leaq 0x1(%rax), %rcx                #  14    0x6040e2  4      OPC=leaq_r64_m16       
  cmpl %edi, %ecx                     #  15    0x6040e6  2      OPC=cmpl_r32_r32       
  xorps %xmm2, %xmm2                  #  16    0x6040e8  3      OPC=xorps_xmm_xmm      
  cvtsi2ssl %ecx, %xmm2               #  17    0x6040eb  4      OPC=cvtsi2ssl_xmm_r32  
  mulss %xmm1, %xmm2                  #  18    0x6040ef  4      OPC=mulss_xmm_xmm      
  addss %xmm0, %xmm2                  #  19    0x6040f3  4      OPC=addss_xmm_xmm      
  cvttss2si %xmm2, %edx               #  20    0x6040f7  4      OPC=cvttss2si_r32_xmm  
  movl %edx, 0x601080(,%rax,4)        #  21    0x6040fb  7      OPC=movl_m32_r32       
  movq %rcx, %rax                     #  22    0x604102  3      OPC=movq_r64_r64       
  jl .L_6040d0                        #  23    0x604105  2      OPC=jl_label           
.L_604107:                            #        0x604107  0      OPC=<label>            
  xorl %eax, %eax                     #  24    0x604107  2      OPC=xorl_r32_r32       
  retq                                #  25    0x604109  1      OPC=retq               
  nop                                 #  26    0x60410a  1      OPC=nop                
  nop                                 #  27    0x60410b  1      OPC=nop                
  nop                                 #  28    0x60410c  1      OPC=nop                
  nop                                 #  29    0x60410d  1      OPC=nop                
  nop                                 #  30    0x60410e  1      OPC=nop                
  nop                                 #  31    0x60410f  1      OPC=nop                
                                                                                       
.size s452, .-s452

