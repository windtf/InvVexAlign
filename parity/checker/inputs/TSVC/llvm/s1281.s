  .text
  .globl s1281
  .type s1281, @function

#! file-offset 0x3df0
#! rip-offset  0x603df0
#! capacity    256 bytes

# Text                               #  Line  RIP       Bytes  Opcode               
.s1281:                              #        0x603df0  0      OPC=<label>          
  testl %edi, %edi                   #  1     0x603df0  2      OPC=testl_r32_r32    
  jle .L_603eea                      #  2     0x603df2  6      OPC=jle_label_1      
  leal (,%rdi,8), %r8d               #  3     0x603df8  8      OPC=leal_r32_m16     
  leal -0x1(,%rdi,8), %ecx           #  4     0x603e00  7      OPC=leal_r32_m16     
  incq %rcx                          #  5     0x603e07  3      OPC=incq_r64         
  cmpl $0x1, %r8d                    #  6     0x603e0a  4      OPC=cmpl_r32_imm8    
  movl $0x1, %edx                    #  7     0x603e0e  5      OPC=movl_r32_imm32   
  cmovgq %rcx, %rdx                  #  8     0x603e13  4      OPC=cmovgq_r64_r64   
  xorl %ecx, %ecx                    #  9     0x603e17  2      OPC=xorl_r32_r32     
  movq %rdx, %rsi                    #  10    0x603e19  3      OPC=movq_r64_r64     
  andq $0xfffffffc, %rsi             #  11    0x603e1c  4      OPC=andq_r64_imm8    
  je .L_603e89                       #  12    0x603e20  2      OPC=je_label         
  pcmpeqd %xmm0, %xmm0               #  13    0x603e22  4      OPC=pcmpeqd_xmm_xmm  
  nop                                #  14    0x603e26  1      OPC=nop              
  nop                                #  15    0x603e27  1      OPC=nop              
  nop                                #  16    0x603e28  1      OPC=nop              
  nop                                #  17    0x603e29  1      OPC=nop              
  nop                                #  18    0x603e2a  1      OPC=nop              
  nop                                #  19    0x603e2b  1      OPC=nop              
  nop                                #  20    0x603e2c  1      OPC=nop              
  nop                                #  21    0x603e2d  1      OPC=nop              
  nop                                #  22    0x603e2e  1      OPC=nop              
  nop                                #  23    0x603e2f  1      OPC=nop              
.L_603e30:                           #        0x603e30  0      OPC=<label>          
  movdqa 0x601480(,%rcx,4), %xmm1    #  24    0x603e30  9      OPC=movdqa_xmm_m128  
  pmulld 0x601280(,%rcx,4), %xmm1    #  25    0x603e39  10     OPC=pmulld_xmm_m128  
  movdqa 0x601680(,%rcx,4), %xmm2    #  26    0x603e43  9      OPC=movdqa_xmm_m128  
  pmulld 0x601080(,%rcx,4), %xmm2    #  27    0x603e4c  10     OPC=pmulld_xmm_m128  
  paddd %xmm1, %xmm2                 #  28    0x603e56  4      OPC=paddd_xmm_xmm    
  paddd 0x601880(,%rcx,4), %xmm2     #  29    0x603e5a  9      OPC=paddd_xmm_m128   
  movdqa %xmm2, %xmm1                #  30    0x603e63  4      OPC=movdqa_xmm_xmm   
  paddd %xmm0, %xmm1                 #  31    0x603e67  4      OPC=paddd_xmm_xmm    
  movdqa %xmm1, 0x601080(,%rcx,4)    #  32    0x603e6b  9      OPC=movdqa_m128_xmm  
  movdqa %xmm2, 0x601280(,%rcx,4)    #  33    0x603e74  9      OPC=movdqa_m128_xmm  
  addq $0x4, %rcx                    #  34    0x603e7d  4      OPC=addq_r64_imm8    
  cmpq %rcx, %rsi                    #  35    0x603e81  3      OPC=cmpq_r64_r64     
  jne .L_603e30                      #  36    0x603e84  2      OPC=jne_label        
  movq %rsi, %rcx                    #  37    0x603e86  3      OPC=movq_r64_r64     
.L_603e89:                           #        0x603e89  0      OPC=<label>          
  cmpq %rcx, %rdx                    #  38    0x603e89  3      OPC=cmpq_r64_r64     
  je .L_603eea                       #  39    0x603e8c  2      OPC=je_label         
  leaq (,%rcx,4), %rdx               #  40    0x603e8e  8      OPC=leaq_r64_m16     
  xorl %esi, %esi                    #  41    0x603e96  2      OPC=xorl_r32_r32     
  nop                                #  42    0x603e98  1      OPC=nop              
  nop                                #  43    0x603e99  1      OPC=nop              
  nop                                #  44    0x603e9a  1      OPC=nop              
  nop                                #  45    0x603e9b  1      OPC=nop              
  nop                                #  46    0x603e9c  1      OPC=nop              
  nop                                #  47    0x603e9d  1      OPC=nop              
  nop                                #  48    0x603e9e  1      OPC=nop              
  nop                                #  49    0x603e9f  1      OPC=nop              
.L_603ea0:                           #        0x603ea0  0      OPC=<label>          
  movl 0x601480(%rdx,%rsi,4), %edi   #  50    0x603ea0  7      OPC=movl_r32_m32     
  imull 0x601280(%rdx,%rsi,4), %edi  #  51    0x603ea7  8      OPC=imull_r32_m32    
  movl 0x601680(%rdx,%rsi,4), %eax   #  52    0x603eaf  7      OPC=movl_r32_m32     
  imull 0x601080(%rdx,%rsi,4), %eax  #  53    0x603eb6  8      OPC=imull_r32_m32    
  addl %edi, %eax                    #  54    0x603ebe  2      OPC=addl_r32_r32     
  movl 0x601880(%rdx,%rsi,4), %edi   #  55    0x603ec0  7      OPC=movl_r32_m32     
  leal (%rax,%rdi,1), %r9d           #  56    0x603ec7  4      OPC=leal_r32_m16     
  leal -0x1(%rdi,%rax,1), %eax       #  57    0x603ecb  4      OPC=leal_r32_m16     
  movl %eax, 0x601080(%rdx,%rsi,4)   #  58    0x603ecf  7      OPC=movl_m32_r32     
  movl %r9d, 0x601280(%rdx,%rsi,4)   #  59    0x603ed6  8      OPC=movl_m32_r32     
  incq %rsi                          #  60    0x603ede  3      OPC=incq_r64         
  movl %esi, %eax                    #  61    0x603ee1  2      OPC=movl_r32_r32     
  addl %ecx, %eax                    #  62    0x603ee3  2      OPC=addl_r32_r32     
  cmpl %r8d, %eax                    #  63    0x603ee5  3      OPC=cmpl_r32_r32     
  jl .L_603ea0                       #  64    0x603ee8  2      OPC=jl_label         
.L_603eea:                           #        0x603eea  0      OPC=<label>          
  xorl %eax, %eax                    #  65    0x603eea  2      OPC=xorl_r32_r32     
  retq                               #  66    0x603eec  1      OPC=retq             
  nop                                #  67    0x603eed  1      OPC=nop              
  nop                                #  68    0x603eee  1      OPC=nop              
  nop                                #  69    0x603eef  1      OPC=nop              
                                                                                    
.size s1281, .-s1281

