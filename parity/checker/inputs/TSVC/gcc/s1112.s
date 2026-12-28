  .text
  .globl s1112
  .type s1112, @function

#! file-offset 0x3430
#! rip-offset  0x603430
#! capacity    112 bytes

# Text                                #  Line  RIP       Bytes  Opcode                    
.s1112:                               #        0x603430  0      OPC=<label>               
  leal (,%rdi,8), %eax                #  1     0x603430  7      OPC=leal_r32_m16          
  testl %eax, %eax                    #  2     0x603437  2      OPC=testl_r32_r32         
  jle .L_60348e                       #  3     0x603439  2      OPC=jle_label             
  leal -0x4(%rax), %ecx               #  4     0x60343b  3      OPC=leal_r32_m16          
  cltq                                #  5     0x60343e  2      OPC=cltq                  
  xorl %edx, %edx                     #  6     0x603440  2      OPC=xorl_r32_r32          
  leaq -0x10(,%rax,4), %rsi           #  7     0x603442  8      OPC=leaq_r64_m16          
  movdqa -0x19d2(%rip), %xmm1         #  8     0x60344a  8      OPC=movdqa_xmm_m128       
  shrl $0x2, %ecx                     #  9     0x603452  3      OPC=shrl_r32_imm8         
  xorl %eax, %eax                     #  10    0x603455  2      OPC=xorl_r32_r32          
  leaq 0x601280(%rsi), %rdi           #  11    0x603457  7      OPC=leaq_r64_m16          
  addl $0x1, %ecx                     #  12    0x60345e  3      OPC=addl_r32_imm8         
  addq $0x601080, %rsi                #  13    0x603461  7      OPC=addq_r64_imm32        
  nop                                 #  14    0x603468  1      OPC=nop                   
  nop                                 #  15    0x603469  1      OPC=nop                   
  nop                                 #  16    0x60346a  1      OPC=nop                   
  nop                                 #  17    0x60346b  1      OPC=nop                   
  nop                                 #  18    0x60346c  1      OPC=nop                   
  nop                                 #  19    0x60346d  1      OPC=nop                   
  nop                                 #  20    0x60346e  1      OPC=nop                   
  nop                                 #  21    0x60346f  1      OPC=nop                   
.L_603470:                            #        0x603470  0      OPC=<label>               
  pshufd $0x1b, (%rdi,%rax,1), %xmm0  #  22    0x603470  6      OPC=pshufd_xmm_m128_imm8  
  addl $0x1, %edx                     #  23    0x603476  3      OPC=addl_r32_imm8         
  paddd %xmm1, %xmm0                  #  24    0x603479  4      OPC=paddd_xmm_xmm         
  pshufd $0x1b, %xmm0, %xmm0          #  25    0x60347d  5      OPC=pshufd_xmm_xmm_imm8   
  movaps %xmm0, (%rsi,%rax,1)         #  26    0x603482  4      OPC=movaps_m128_xmm       
  subq $0x10, %rax                    #  27    0x603486  4      OPC=subq_r64_imm8         
  cmpl %edx, %ecx                     #  28    0x60348a  2      OPC=cmpl_r32_r32          
  ja .L_603470                        #  29    0x60348c  2      OPC=ja_label              
.L_60348e:                            #        0x60348e  0      OPC=<label>               
  xorl %eax, %eax                     #  30    0x60348e  2      OPC=xorl_r32_r32          
  retq                                #  31    0x603490  1      OPC=retq                  
  nop                                 #  32    0x603491  1      OPC=nop                   
  nop                                 #  33    0x603492  1      OPC=nop                   
  nop                                 #  34    0x603493  1      OPC=nop                   
  nop                                 #  35    0x603494  1      OPC=nop                   
  nop                                 #  36    0x603495  1      OPC=nop                   
  nop                                 #  37    0x603496  1      OPC=nop                   
  nop                                 #  38    0x603497  1      OPC=nop                   
  nop                                 #  39    0x603498  1      OPC=nop                   
  nop                                 #  40    0x603499  1      OPC=nop                   
  nop                                 #  41    0x60349a  1      OPC=nop                   
  nop                                 #  42    0x60349b  1      OPC=nop                   
  nop                                 #  43    0x60349c  1      OPC=nop                   
  nop                                 #  44    0x60349d  1      OPC=nop                   
  nop                                 #  45    0x60349e  1      OPC=nop                   
  nop                                 #  46    0x60349f  1      OPC=nop                   
                                                                                          
.size s1112, .-s1112

