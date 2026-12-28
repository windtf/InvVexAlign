  .text
  .globl s1251
  .type s1251, @function

#! file-offset 0x3ca0
#! rip-offset  0x603ca0
#! capacity    240 bytes

# Text                               #  Line  RIP       Bytes  Opcode               
.s1251:                              #        0x603ca0  0      OPC=<label>          
  testl %edi, %edi                   #  1     0x603ca0  2      OPC=testl_r32_r32    
  jle .L_603d7e                      #  2     0x603ca2  6      OPC=jle_label_1      
  leal (,%rdi,8), %r8d               #  3     0x603ca8  8      OPC=leal_r32_m16     
  leal -0x1(,%rdi,8), %ecx           #  4     0x603cb0  7      OPC=leal_r32_m16     
  incq %rcx                          #  5     0x603cb7  3      OPC=incq_r64         
  cmpl $0x1, %r8d                    #  6     0x603cba  4      OPC=cmpl_r32_imm8    
  movl $0x1, %edx                    #  7     0x603cbe  5      OPC=movl_r32_imm32   
  cmovgq %rcx, %rdx                  #  8     0x603cc3  4      OPC=cmovgq_r64_r64   
  xorl %ecx, %ecx                    #  9     0x603cc7  2      OPC=xorl_r32_r32     
  movq %rdx, %rsi                    #  10    0x603cc9  3      OPC=movq_r64_r64     
  andq $0xfffffffc, %rsi             #  11    0x603ccc  4      OPC=andq_r64_imm8    
  je .L_603d2c                       #  12    0x603cd0  2      OPC=je_label         
  nop                                #  13    0x603cd2  1      OPC=nop              
  nop                                #  14    0x603cd3  1      OPC=nop              
  nop                                #  15    0x603cd4  1      OPC=nop              
  nop                                #  16    0x603cd5  1      OPC=nop              
  nop                                #  17    0x603cd6  1      OPC=nop              
  nop                                #  18    0x603cd7  1      OPC=nop              
  nop                                #  19    0x603cd8  1      OPC=nop              
  nop                                #  20    0x603cd9  1      OPC=nop              
  nop                                #  21    0x603cda  1      OPC=nop              
  nop                                #  22    0x603cdb  1      OPC=nop              
  nop                                #  23    0x603cdc  1      OPC=nop              
  nop                                #  24    0x603cdd  1      OPC=nop              
  nop                                #  25    0x603cde  1      OPC=nop              
  nop                                #  26    0x603cdf  1      OPC=nop              
.L_603ce0:                           #        0x603ce0  0      OPC=<label>          
  movdqa 0x601480(,%rcx,4), %xmm0    #  27    0x603ce0  9      OPC=movdqa_xmm_m128  
  paddd 0x601280(,%rcx,4), %xmm0     #  28    0x603ce9  9      OPC=paddd_xmm_m128   
  movdqa 0x601680(,%rcx,4), %xmm1    #  29    0x603cf2  9      OPC=movdqa_xmm_m128  
  paddd 0x601080(,%rcx,4), %xmm1     #  30    0x603cfb  9      OPC=paddd_xmm_m128   
  movdqa %xmm1, 0x601280(,%rcx,4)    #  31    0x603d04  9      OPC=movdqa_m128_xmm  
  pmulld 0x601880(,%rcx,4), %xmm0    #  32    0x603d0d  10     OPC=pmulld_xmm_m128  
  movdqa %xmm0, 0x601080(,%rcx,4)    #  33    0x603d17  9      OPC=movdqa_m128_xmm  
  addq $0x4, %rcx                    #  34    0x603d20  4      OPC=addq_r64_imm8    
  cmpq %rcx, %rsi                    #  35    0x603d24  3      OPC=cmpq_r64_r64     
  jne .L_603ce0                      #  36    0x603d27  2      OPC=jne_label        
  movq %rsi, %rcx                    #  37    0x603d29  3      OPC=movq_r64_r64     
.L_603d2c:                           #        0x603d2c  0      OPC=<label>          
  cmpq %rcx, %rdx                    #  38    0x603d2c  3      OPC=cmpq_r64_r64     
  je .L_603d7e                       #  39    0x603d2f  2      OPC=je_label         
  leaq (,%rcx,4), %rdx               #  40    0x603d31  8      OPC=leaq_r64_m16     
  xorl %esi, %esi                    #  41    0x603d39  2      OPC=xorl_r32_r32     
  nop                                #  42    0x603d3b  1      OPC=nop              
  nop                                #  43    0x603d3c  1      OPC=nop              
  nop                                #  44    0x603d3d  1      OPC=nop              
  nop                                #  45    0x603d3e  1      OPC=nop              
  nop                                #  46    0x603d3f  1      OPC=nop              
.L_603d40:                           #        0x603d40  0      OPC=<label>          
  movl 0x601480(%rdx,%rsi,4), %edi   #  47    0x603d40  7      OPC=movl_r32_m32     
  addl 0x601280(%rdx,%rsi,4), %edi   #  48    0x603d47  7      OPC=addl_r32_m32     
  movl 0x601680(%rdx,%rsi,4), %eax   #  49    0x603d4e  7      OPC=movl_r32_m32     
  addl 0x601080(%rdx,%rsi,4), %eax   #  50    0x603d55  7      OPC=addl_r32_m32     
  movl %eax, 0x601280(%rdx,%rsi,4)   #  51    0x603d5c  7      OPC=movl_m32_r32     
  imull 0x601880(%rdx,%rsi,4), %edi  #  52    0x603d63  8      OPC=imull_r32_m32    
  movl %edi, 0x601080(%rdx,%rsi,4)   #  53    0x603d6b  7      OPC=movl_m32_r32     
  incq %rsi                          #  54    0x603d72  3      OPC=incq_r64         
  movl %esi, %eax                    #  55    0x603d75  2      OPC=movl_r32_r32     
  addl %ecx, %eax                    #  56    0x603d77  2      OPC=addl_r32_r32     
  cmpl %r8d, %eax                    #  57    0x603d79  3      OPC=cmpl_r32_r32     
  jl .L_603d40                       #  58    0x603d7c  2      OPC=jl_label         
.L_603d7e:                           #        0x603d7e  0      OPC=<label>          
  xorl %eax, %eax                    #  59    0x603d7e  2      OPC=xorl_r32_r32     
  retq                               #  60    0x603d80  1      OPC=retq             
  nop                                #  61    0x603d81  1      OPC=nop              
  nop                                #  62    0x603d82  1      OPC=nop              
  nop                                #  63    0x603d83  1      OPC=nop              
  nop                                #  64    0x603d84  1      OPC=nop              
  nop                                #  65    0x603d85  1      OPC=nop              
  nop                                #  66    0x603d86  1      OPC=nop              
  nop                                #  67    0x603d87  1      OPC=nop              
  nop                                #  68    0x603d88  1      OPC=nop              
  nop                                #  69    0x603d89  1      OPC=nop              
  nop                                #  70    0x603d8a  1      OPC=nop              
  nop                                #  71    0x603d8b  1      OPC=nop              
  nop                                #  72    0x603d8c  1      OPC=nop              
  nop                                #  73    0x603d8d  1      OPC=nop              
  nop                                #  74    0x603d8e  1      OPC=nop              
  nop                                #  75    0x603d8f  1      OPC=nop              
                                                                                    
.size s1251, .-s1251

