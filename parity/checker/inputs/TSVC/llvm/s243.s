  .text
  .globl s243
  .type s243, @function

#! file-offset 0x39c0
#! rip-offset  0x6039c0
#! capacity    272 bytes

# Text                               #  Line  RIP       Bytes  Opcode               
.s243:                               #        0x6039c0  0      OPC=<label>          
  leal -0x1(,%rdi,8), %eax           #  1     0x6039c0  7      OPC=leal_r32_m16     
  testl %eax, %eax                   #  2     0x6039c7  2      OPC=testl_r32_r32    
  jle .L_603ac4                      #  3     0x6039c9  6      OPC=jle_label_1      
  leal -0x2(,%rdi,8), %eax           #  4     0x6039cf  7      OPC=leal_r32_m16     
  orq $0x1, %rax                     #  5     0x6039d6  4      OPC=orq_r64_imm8     
  xorl %edx, %edx                    #  6     0x6039da  2      OPC=xorl_r32_r32     
  movq %rax, %rcx                    #  7     0x6039dc  3      OPC=movq_r64_r64     
  addq $0xfffffffd, %rcx             #  8     0x6039df  4      OPC=addq_r64_imm8    
  je .L_603a62                       #  9     0x6039e3  2      OPC=je_label         
  leal -0x2(,%rdi,8), %edx           #  10    0x6039e5  7      OPC=leal_r32_m16     
  movl $0x2, %esi                    #  11    0x6039ec  5      OPC=movl_r32_imm32   
  nop                                #  12    0x6039f1  1      OPC=nop              
  nop                                #  13    0x6039f2  1      OPC=nop              
  nop                                #  14    0x6039f3  1      OPC=nop              
  nop                                #  15    0x6039f4  1      OPC=nop              
  nop                                #  16    0x6039f5  1      OPC=nop              
  nop                                #  17    0x6039f6  1      OPC=nop              
  nop                                #  18    0x6039f7  1      OPC=nop              
  nop                                #  19    0x6039f8  1      OPC=nop              
  nop                                #  20    0x6039f9  1      OPC=nop              
  nop                                #  21    0x6039fa  1      OPC=nop              
  nop                                #  22    0x6039fb  1      OPC=nop              
  nop                                #  23    0x6039fc  1      OPC=nop              
  nop                                #  24    0x6039fd  1      OPC=nop              
  nop                                #  25    0x6039fe  1      OPC=nop              
  nop                                #  26    0x6039ff  1      OPC=nop              
.L_603a00:                           #        0x603a00  0      OPC=<label>          
  movdqa 0x601678(,%rsi,4), %xmm0    #  27    0x603a00  9      OPC=movdqa_xmm_m128  
  movdqa 0x601478(,%rsi,4), %xmm1    #  28    0x603a09  9      OPC=movdqa_xmm_m128  
  pmulld %xmm0, %xmm1                #  29    0x603a12  5      OPC=pmulld_xmm_xmm   
  paddd 0x601278(,%rsi,4), %xmm1     #  30    0x603a17  9      OPC=paddd_xmm_m128   
  movdqa 0x601878(,%rsi,4), %xmm2    #  31    0x603a20  9      OPC=movdqa_xmm_m128  
  pmulld %xmm0, %xmm2                #  32    0x603a29  5      OPC=pmulld_xmm_xmm   
  paddd %xmm1, %xmm2                 #  33    0x603a2e  4      OPC=paddd_xmm_xmm    
  movdqa %xmm2, 0x601278(,%rsi,4)    #  34    0x603a32  9      OPC=movdqa_m128_xmm  
  movdqu 0x60107c(,%rsi,4), %xmm1    #  35    0x603a3b  9      OPC=movdqu_xmm_m128  
  pmulld %xmm0, %xmm1                #  36    0x603a44  5      OPC=pmulld_xmm_xmm   
  paddd %xmm2, %xmm1                 #  37    0x603a49  4      OPC=paddd_xmm_xmm    
  movdqa %xmm1, 0x601078(,%rsi,4)    #  38    0x603a4d  9      OPC=movdqa_m128_xmm  
  addq $0x4, %rsi                    #  39    0x603a56  4      OPC=addq_r64_imm8    
  cmpq %rsi, %rdx                    #  40    0x603a5a  3      OPC=cmpq_r64_r64     
  jne .L_603a00                      #  41    0x603a5d  2      OPC=jne_label        
  movq %rcx, %rdx                    #  42    0x603a5f  3      OPC=movq_r64_r64     
.L_603a62:                           #        0x603a62  0      OPC=<label>          
  cmpq %rdx, %rax                    #  43    0x603a62  3      OPC=cmpq_r64_r64     
  je .L_603ac4                       #  44    0x603a65  2      OPC=je_label         
  leal -0x1(,%rdi,8), %r8d           #  45    0x603a67  8      OPC=leal_r32_m16     
  leaq (,%rdx,4), %rcx               #  46    0x603a6f  8      OPC=leaq_r64_m16     
  subl %edx, %r8d                    #  47    0x603a77  3      OPC=subl_r32_r32     
  xorl %edx, %edx                    #  48    0x603a7a  2      OPC=xorl_r32_r32     
  nop                                #  49    0x603a7c  1      OPC=nop              
  nop                                #  50    0x603a7d  1      OPC=nop              
  nop                                #  51    0x603a7e  1      OPC=nop              
  nop                                #  52    0x603a7f  1      OPC=nop              
.L_603a80:                           #        0x603a80  0      OPC=<label>          
  movl 0x601680(%rcx,%rdx,4), %esi   #  53    0x603a80  7      OPC=movl_r32_m32     
  movl 0x601480(%rcx,%rdx,4), %edi   #  54    0x603a87  7      OPC=movl_r32_m32     
  imull %esi, %edi                   #  55    0x603a8e  3      OPC=imull_r32_r32    
  addl 0x601280(%rcx,%rdx,4), %edi   #  56    0x603a91  7      OPC=addl_r32_m32     
  movl 0x601880(%rcx,%rdx,4), %eax   #  57    0x603a98  7      OPC=movl_r32_m32     
  imull %esi, %eax                   #  58    0x603a9f  3      OPC=imull_r32_r32    
  addl %edi, %eax                    #  59    0x603aa2  2      OPC=addl_r32_r32     
  movl %eax, 0x601280(%rcx,%rdx,4)   #  60    0x603aa4  7      OPC=movl_m32_r32     
  imull 0x601084(%rcx,%rdx,4), %esi  #  61    0x603aab  8      OPC=imull_r32_m32    
  addl %eax, %esi                    #  62    0x603ab3  2      OPC=addl_r32_r32     
  movl %esi, 0x601080(%rcx,%rdx,4)   #  63    0x603ab5  7      OPC=movl_m32_r32     
  incq %rdx                          #  64    0x603abc  3      OPC=incq_r64         
  cmpl %edx, %r8d                    #  65    0x603abf  3      OPC=cmpl_r32_r32     
  jne .L_603a80                      #  66    0x603ac2  2      OPC=jne_label        
.L_603ac4:                           #        0x603ac4  0      OPC=<label>          
  xorl %eax, %eax                    #  67    0x603ac4  2      OPC=xorl_r32_r32     
  retq                               #  68    0x603ac6  1      OPC=retq             
  nop                                #  69    0x603ac7  1      OPC=nop              
  nop                                #  70    0x603ac8  1      OPC=nop              
  nop                                #  71    0x603ac9  1      OPC=nop              
  nop                                #  72    0x603aca  1      OPC=nop              
  nop                                #  73    0x603acb  1      OPC=nop              
  nop                                #  74    0x603acc  1      OPC=nop              
  nop                                #  75    0x603acd  1      OPC=nop              
  nop                                #  76    0x603ace  1      OPC=nop              
  nop                                #  77    0x603acf  1      OPC=nop              
                                                                                    
.size s243, .-s243

