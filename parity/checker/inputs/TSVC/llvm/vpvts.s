  .text
  .globl vpvts
  .type vpvts, @function

#! file-offset 0x4330
#! rip-offset  0x604330
#! capacity    192 bytes

# Text                             #  Line  RIP       Bytes  Opcode                   
.vpvts:                            #        0x604330  0      OPC=<label>              
  testl %edi, %edi                 #  1     0x604330  2      OPC=testl_r32_r32        
  jle .L_6043e8                    #  2     0x604332  6      OPC=jle_label_1          
  leal (,%rdi,8), %eax             #  3     0x604338  7      OPC=leal_r32_m16         
  leal -0x1(,%rdi,8), %edx         #  4     0x60433f  7      OPC=leal_r32_m16         
  incq %rdx                        #  5     0x604346  3      OPC=incq_r64             
  cmpl $0x1, %eax                  #  6     0x604349  3      OPC=cmpl_r32_imm8        
  movl $0x1, %ecx                  #  7     0x60434c  5      OPC=movl_r32_imm32       
  cmovgq %rdx, %rcx                #  8     0x604351  4      OPC=cmovgq_r64_r64       
  xorl %edi, %edi                  #  9     0x604355  2      OPC=xorl_r32_r32         
  movq %rcx, %rdx                  #  10    0x604357  3      OPC=movq_r64_r64         
  andq $0xfffffff8, %rdx           #  11    0x60435a  4      OPC=andq_r64_imm8        
  je .L_6043c0                     #  12    0x60435e  2      OPC=je_label             
  movd %esi, %xmm0                 #  13    0x604360  4      OPC=movd_xmm_r32         
  pshufd $0x0, %xmm0, %xmm0        #  14    0x604364  5      OPC=pshufd_xmm_xmm_imm8  
  xorl %edi, %edi                  #  15    0x604369  2      OPC=xorl_r32_r32         
  nop                              #  16    0x60436b  1      OPC=nop                  
  nop                              #  17    0x60436c  1      OPC=nop                  
  nop                              #  18    0x60436d  1      OPC=nop                  
  nop                              #  19    0x60436e  1      OPC=nop                  
  nop                              #  20    0x60436f  1      OPC=nop                  
.L_604370:                         #        0x604370  0      OPC=<label>              
  movdqa 0x601280(,%rdi,4), %xmm1  #  21    0x604370  9      OPC=movdqa_xmm_m128      
  pmulld %xmm0, %xmm1              #  22    0x604379  5      OPC=pmulld_xmm_xmm       
  movdqa 0x601290(,%rdi,4), %xmm2  #  23    0x60437e  9      OPC=movdqa_xmm_m128      
  pmulld %xmm0, %xmm2              #  24    0x604387  5      OPC=pmulld_xmm_xmm       
  movdqa 0x601090(,%rdi,4), %xmm3  #  25    0x60438c  9      OPC=movdqa_xmm_m128      
  paddd 0x601080(,%rdi,4), %xmm1   #  26    0x604395  9      OPC=paddd_xmm_m128       
  paddd %xmm2, %xmm3               #  27    0x60439e  4      OPC=paddd_xmm_xmm        
  movdqa %xmm1, 0x601080(,%rdi,4)  #  28    0x6043a2  9      OPC=movdqa_m128_xmm      
  movdqa %xmm3, 0x601090(,%rdi,4)  #  29    0x6043ab  9      OPC=movdqa_m128_xmm      
  addq $0x8, %rdi                  #  30    0x6043b4  4      OPC=addq_r64_imm8        
  cmpq %rdi, %rdx                  #  31    0x6043b8  3      OPC=cmpq_r64_r64         
  jne .L_604370                    #  32    0x6043bb  2      OPC=jne_label            
  movq %rdx, %rdi                  #  33    0x6043bd  3      OPC=movq_r64_r64         
.L_6043c0:                         #        0x6043c0  0      OPC=<label>              
  cmpq %rdi, %rcx                  #  34    0x6043c0  3      OPC=cmpq_r64_r64         
  je .L_6043e8                     #  35    0x6043c3  2      OPC=je_label             
  nop                              #  36    0x6043c5  1      OPC=nop                  
  nop                              #  37    0x6043c6  1      OPC=nop                  
  nop                              #  38    0x6043c7  1      OPC=nop                  
  nop                              #  39    0x6043c8  1      OPC=nop                  
  nop                              #  40    0x6043c9  1      OPC=nop                  
  nop                              #  41    0x6043ca  1      OPC=nop                  
  nop                              #  42    0x6043cb  1      OPC=nop                  
  nop                              #  43    0x6043cc  1      OPC=nop                  
  nop                              #  44    0x6043cd  1      OPC=nop                  
  nop                              #  45    0x6043ce  1      OPC=nop                  
  nop                              #  46    0x6043cf  1      OPC=nop                  
.L_6043d0:                         #        0x6043d0  0      OPC=<label>              
  movl 0x601280(,%rdi,4), %ecx     #  47    0x6043d0  7      OPC=movl_r32_m32         
  imull %esi, %ecx                 #  48    0x6043d7  3      OPC=imull_r32_r32        
  addl %ecx, 0x601080(,%rdi,4)     #  49    0x6043da  7      OPC=addl_m32_r32         
  incq %rdi                        #  50    0x6043e1  3      OPC=incq_r64             
  cmpl %eax, %edi                  #  51    0x6043e4  2      OPC=cmpl_r32_r32         
  jl .L_6043d0                     #  52    0x6043e6  2      OPC=jl_label             
.L_6043e8:                         #        0x6043e8  0      OPC=<label>              
  xorl %eax, %eax                  #  53    0x6043e8  2      OPC=xorl_r32_r32         
  retq                             #  54    0x6043ea  1      OPC=retq                 
  nop                              #  55    0x6043eb  1      OPC=nop                  
  nop                              #  56    0x6043ec  1      OPC=nop                  
  nop                              #  57    0x6043ed  1      OPC=nop                  
  nop                              #  58    0x6043ee  1      OPC=nop                  
  nop                              #  59    0x6043ef  1      OPC=nop                  
                                                                                      
.size vpvts, .-vpvts

