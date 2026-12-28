  .text
  .globl s162
  .type s162, @function

#! file-offset 0x36a0
#! rip-offset  0x6036a0
#! capacity    224 bytes

# Text                             #  Line  RIP       Bytes  Opcode               
.s162:                             #        0x6036a0  0      OPC=<label>          
  leal -0x1(,%rdi,8), %eax         #  1     0x6036a0  7      OPC=leal_r32_m16     
  testl %eax, %eax                 #  2     0x6036a7  2      OPC=testl_r32_r32    
  jle .L_603775                    #  3     0x6036a9  6      OPC=jle_label_1      
  leal -0x2(,%rdi,8), %eax         #  4     0x6036af  7      OPC=leal_r32_m16     
  orq $0x1, %rax                   #  5     0x6036b6  4      OPC=orq_r64_imm8     
  xorl %edx, %edx                  #  6     0x6036ba  2      OPC=xorl_r32_r32     
  movq %rax, %rcx                  #  7     0x6036bc  3      OPC=movq_r64_r64     
  addq $0xfffffff9, %rcx           #  8     0x6036bf  4      OPC=addq_r64_imm8    
  je .L_60373e                     #  9     0x6036c3  2      OPC=je_label         
  leal -0x2(,%rdi,8), %edx         #  10    0x6036c5  7      OPC=leal_r32_m16     
  addq $0xfffffffa, %rdx           #  11    0x6036cc  4      OPC=addq_r64_imm8    
  xorl %esi, %esi                  #  12    0x6036d0  2      OPC=xorl_r32_r32     
  nop                              #  13    0x6036d2  1      OPC=nop              
  nop                              #  14    0x6036d3  1      OPC=nop              
  nop                              #  15    0x6036d4  1      OPC=nop              
  nop                              #  16    0x6036d5  1      OPC=nop              
  nop                              #  17    0x6036d6  1      OPC=nop              
  nop                              #  18    0x6036d7  1      OPC=nop              
  nop                              #  19    0x6036d8  1      OPC=nop              
  nop                              #  20    0x6036d9  1      OPC=nop              
  nop                              #  21    0x6036da  1      OPC=nop              
  nop                              #  22    0x6036db  1      OPC=nop              
  nop                              #  23    0x6036dc  1      OPC=nop              
  nop                              #  24    0x6036dd  1      OPC=nop              
  nop                              #  25    0x6036de  1      OPC=nop              
  nop                              #  26    0x6036df  1      OPC=nop              
.L_6036e0:                         #        0x6036e0  0      OPC=<label>          
  movdqu 0x601084(,%rsi,4), %xmm0  #  27    0x6036e0  9      OPC=movdqu_xmm_m128  
  movdqu 0x601094(,%rsi,4), %xmm1  #  28    0x6036e9  9      OPC=movdqu_xmm_m128  
  movdqa 0x601480(,%rsi,4), %xmm2  #  29    0x6036f2  9      OPC=movdqa_xmm_m128  
  movdqa 0x601490(,%rsi,4), %xmm3  #  30    0x6036fb  9      OPC=movdqa_xmm_m128  
  pmulld 0x601280(,%rsi,4), %xmm2  #  31    0x603704  10     OPC=pmulld_xmm_m128  
  pmulld 0x601290(,%rsi,4), %xmm3  #  32    0x60370e  10     OPC=pmulld_xmm_m128  
  paddd %xmm0, %xmm2               #  33    0x603718  4      OPC=paddd_xmm_xmm    
  paddd %xmm1, %xmm3               #  34    0x60371c  4      OPC=paddd_xmm_xmm    
  movdqa %xmm2, 0x601080(,%rsi,4)  #  35    0x603720  9      OPC=movdqa_m128_xmm  
  movdqa %xmm3, 0x601090(,%rsi,4)  #  36    0x603729  9      OPC=movdqa_m128_xmm  
  addq $0x8, %rsi                  #  37    0x603732  4      OPC=addq_r64_imm8    
  cmpq %rsi, %rdx                  #  38    0x603736  3      OPC=cmpq_r64_r64     
  jne .L_6036e0                    #  39    0x603739  2      OPC=jne_label        
  movq %rcx, %rdx                  #  40    0x60373b  3      OPC=movq_r64_r64     
.L_60373e:                         #        0x60373e  0      OPC=<label>          
  cmpq %rdx, %rax                  #  41    0x60373e  3      OPC=cmpq_r64_r64     
  je .L_603775                     #  42    0x603741  2      OPC=je_label         
  leal -0x1(,%rdi,8), %eax         #  43    0x603743  7      OPC=leal_r32_m16     
  nop                              #  44    0x60374a  1      OPC=nop              
  nop                              #  45    0x60374b  1      OPC=nop              
  nop                              #  46    0x60374c  1      OPC=nop              
  nop                              #  47    0x60374d  1      OPC=nop              
  nop                              #  48    0x60374e  1      OPC=nop              
  nop                              #  49    0x60374f  1      OPC=nop              
.L_603750:                         #        0x603750  0      OPC=<label>          
  movl 0x601480(,%rdx,4), %ecx     #  50    0x603750  7      OPC=movl_r32_m32     
  imull 0x601280(,%rdx,4), %ecx    #  51    0x603757  8      OPC=imull_r32_m32    
  addl 0x601084(,%rdx,4), %ecx     #  52    0x60375f  7      OPC=addl_r32_m32     
  movl %ecx, 0x601080(,%rdx,4)     #  53    0x603766  7      OPC=movl_m32_r32     
  leaq 0x1(%rdx), %rdx             #  54    0x60376d  4      OPC=leaq_r64_m16     
  cmpl %edx, %eax                  #  55    0x603771  2      OPC=cmpl_r32_r32     
  jne .L_603750                    #  56    0x603773  2      OPC=jne_label        
.L_603775:                         #        0x603775  0      OPC=<label>          
  xorl %eax, %eax                  #  57    0x603775  2      OPC=xorl_r32_r32     
  retq                             #  58    0x603777  1      OPC=retq             
  nop                              #  59    0x603778  1      OPC=nop              
  nop                              #  60    0x603779  1      OPC=nop              
  nop                              #  61    0x60377a  1      OPC=nop              
  nop                              #  62    0x60377b  1      OPC=nop              
  nop                              #  63    0x60377c  1      OPC=nop              
  nop                              #  64    0x60377d  1      OPC=nop              
  nop                              #  65    0x60377e  1      OPC=nop              
  nop                              #  66    0x60377f  1      OPC=nop              
                                                                                  
.size s162, .-s162

