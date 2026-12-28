  .text
  .globl s452
  .type s452, @function

#! file-offset 0x4580
#! rip-offset  0x604580
#! capacity    112 bytes

# Text                            #  Line  RIP       Bytes  Opcode                 
.s452:                            #        0x604580  0      OPC=<label>            
  leal (,%rdi,8), %eax            #  1     0x604580  7      OPC=leal_r32_m16       
  testl %eax, %eax                #  2     0x604587  2      OPC=testl_r32_r32      
  jle .L_6045e9                   #  3     0x604589  2      OPC=jle_label          
  subl $0x4, %eax                 #  4     0x60458b  3      OPC=subl_r32_imm8      
  movdqa -0x2af6(%rip), %xmm5     #  5     0x60458e  8      OPC=movdqa_xmm_m128    
  shrl $0x2, %eax                 #  6     0x604596  3      OPC=shrl_r32_imm8      
  xorl %edx, %edx                 #  7     0x604599  2      OPC=xorl_r32_r32       
  movdqa -0x2b13(%rip), %xmm2     #  8     0x60459b  8      OPC=movdqa_xmm_m128    
  leal 0x1(%rax), %ecx            #  9     0x6045a3  3      OPC=leal_r32_m16       
  xorl %eax, %eax                 #  10    0x6045a6  2      OPC=xorl_r32_r32       
  movdqa -0x2b30(%rip), %xmm4     #  11    0x6045a8  8      OPC=movdqa_xmm_m128    
.L_6045b0:                        #        0x6045b0  0      OPC=<label>            
  movdqa %xmm2, %xmm1             #  12    0x6045b0  4      OPC=movdqa_xmm_xmm     
  cvtdq2ps 0x601480(%rax), %xmm0  #  13    0x6045b4  7      OPC=cvtdq2ps_xmm_m128  
  cvtdq2ps 0x601280(%rax), %xmm3  #  14    0x6045bb  7      OPC=cvtdq2ps_xmm_m128  
  addl $0x1, %edx                 #  15    0x6045c2  3      OPC=addl_r32_imm8      
  addq $0x10, %rax                #  16    0x6045c5  4      OPC=addq_r64_imm8      
  paddd %xmm5, %xmm2              #  17    0x6045c9  4      OPC=paddd_xmm_xmm      
  paddd %xmm4, %xmm1              #  18    0x6045cd  4      OPC=paddd_xmm_xmm      
  cvtdq2ps %xmm1, %xmm1           #  19    0x6045d1  3      OPC=cvtdq2ps_xmm_xmm   
  mulps %xmm1, %xmm0              #  20    0x6045d4  3      OPC=mulps_xmm_xmm      
  addps %xmm3, %xmm0              #  21    0x6045d7  3      OPC=addps_xmm_xmm      
  cvttps2dq %xmm0, %xmm0          #  22    0x6045da  4      OPC=cvttps2dq_xmm_xmm  
  movaps %xmm0, 0x601070(%rax)    #  23    0x6045de  7      OPC=movaps_m128_xmm    
  cmpl %ecx, %edx                 #  24    0x6045e5  2      OPC=cmpl_r32_r32       
  jb .L_6045b0                    #  25    0x6045e7  2      OPC=jb_label           
.L_6045e9:                        #        0x6045e9  0      OPC=<label>            
  xorl %eax, %eax                 #  26    0x6045e9  2      OPC=xorl_r32_r32       
  retq                            #  27    0x6045eb  1      OPC=retq               
  nop                             #  28    0x6045ec  1      OPC=nop                
  nop                             #  29    0x6045ed  1      OPC=nop                
  nop                             #  30    0x6045ee  1      OPC=nop                
  nop                             #  31    0x6045ef  1      OPC=nop                
                                                                                   
.size s452, .-s452

