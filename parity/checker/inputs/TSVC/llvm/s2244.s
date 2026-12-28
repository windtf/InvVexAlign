  .text
  .globl s2244
  .type s2244, @function

#! file-offset 0x3ad0
#! rip-offset  0x603ad0
#! capacity    256 bytes

# Text                              #  Line  RIP       Bytes  Opcode               
.s2244:                             #        0x603ad0  0      OPC=<label>          
  leal -0x1(,%rdi,8), %eax          #  1     0x603ad0  7      OPC=leal_r32_m16     
  testl %eax, %eax                  #  2     0x603ad7  2      OPC=testl_r32_r32    
  jle .L_603bcc                     #  3     0x603ad9  6      OPC=jle_label_1      
  leal -0x2(,%rdi,8), %eax          #  4     0x603adf  7      OPC=leal_r32_m16     
  orq $0x1, %rax                    #  5     0x603ae6  4      OPC=orq_r64_imm8     
  xorl %edx, %edx                   #  6     0x603aea  2      OPC=xorl_r32_r32     
  movq %rax, %rcx                   #  7     0x603aec  3      OPC=movq_r64_r64     
  addq $0xfffffff9, %rcx            #  8     0x603aef  4      OPC=addq_r64_imm8    
  je .L_603b7e                      #  9     0x603af3  6      OPC=je_label_1       
  leal -0x2(,%rdi,8), %edx          #  10    0x603af9  7      OPC=leal_r32_m16     
  addq $0xfffffffa, %rdx            #  11    0x603b00  4      OPC=addq_r64_imm8    
  xorl %esi, %esi                   #  12    0x603b04  2      OPC=xorl_r32_r32     
  nop                               #  13    0x603b06  1      OPC=nop              
  nop                               #  14    0x603b07  1      OPC=nop              
  nop                               #  15    0x603b08  1      OPC=nop              
  nop                               #  16    0x603b09  1      OPC=nop              
  nop                               #  17    0x603b0a  1      OPC=nop              
  nop                               #  18    0x603b0b  1      OPC=nop              
  nop                               #  19    0x603b0c  1      OPC=nop              
  nop                               #  20    0x603b0d  1      OPC=nop              
  nop                               #  21    0x603b0e  1      OPC=nop              
  nop                               #  22    0x603b0f  1      OPC=nop              
.L_603b10:                          #        0x603b10  0      OPC=<label>          
  movdqa 0x601280(,%rsi,4), %xmm0   #  23    0x603b10  9      OPC=movdqa_xmm_m128  
  movdqa 0x601290(,%rsi,4), %xmm1   #  24    0x603b19  9      OPC=movdqa_xmm_m128  
  movdqa 0x601890(,%rsi,4), %xmm2   #  25    0x603b22  9      OPC=movdqa_xmm_m128  
  movdqa 0x601880(,%rsi,4), %xmm3   #  26    0x603b2b  9      OPC=movdqa_xmm_m128  
  paddd %xmm0, %xmm3                #  27    0x603b34  4      OPC=paddd_xmm_xmm    
  paddd %xmm1, %xmm2                #  28    0x603b38  4      OPC=paddd_xmm_xmm    
  movdqu %xmm3, 0x601084(,%rsi,4)   #  29    0x603b3c  9      OPC=movdqu_m128_xmm  
  movdqu %xmm2, 0x601094(,%rsi,4)   #  30    0x603b45  9      OPC=movdqu_m128_xmm  
  paddd 0x601480(,%rsi,4), %xmm0    #  31    0x603b4e  9      OPC=paddd_xmm_m128   
  paddd 0x601490(,%rsi,4), %xmm1    #  32    0x603b57  9      OPC=paddd_xmm_m128   
  movdqa %xmm0, 0x601080(,%rsi,4)   #  33    0x603b60  9      OPC=movdqa_m128_xmm  
  movdqa %xmm1, 0x601090(,%rsi,4)   #  34    0x603b69  9      OPC=movdqa_m128_xmm  
  addq $0x8, %rsi                   #  35    0x603b72  4      OPC=addq_r64_imm8    
  cmpq %rsi, %rdx                   #  36    0x603b76  3      OPC=cmpq_r64_r64     
  jne .L_603b10                     #  37    0x603b79  2      OPC=jne_label        
  movq %rcx, %rdx                   #  38    0x603b7b  3      OPC=movq_r64_r64     
.L_603b7e:                          #        0x603b7e  0      OPC=<label>          
  cmpq %rdx, %rax                   #  39    0x603b7e  3      OPC=cmpq_r64_r64     
  je .L_603bcc                      #  40    0x603b81  2      OPC=je_label         
  leal -0x1(,%rdi,8), %eax          #  41    0x603b83  7      OPC=leal_r32_m16     
  leaq (,%rdx,4), %rcx              #  42    0x603b8a  8      OPC=leaq_r64_m16     
  subl %edx, %eax                   #  43    0x603b92  2      OPC=subl_r32_r32     
  xorl %edx, %edx                   #  44    0x603b94  2      OPC=xorl_r32_r32     
  nop                               #  45    0x603b96  1      OPC=nop              
  nop                               #  46    0x603b97  1      OPC=nop              
  nop                               #  47    0x603b98  1      OPC=nop              
  nop                               #  48    0x603b99  1      OPC=nop              
  nop                               #  49    0x603b9a  1      OPC=nop              
  nop                               #  50    0x603b9b  1      OPC=nop              
  nop                               #  51    0x603b9c  1      OPC=nop              
  nop                               #  52    0x603b9d  1      OPC=nop              
  nop                               #  53    0x603b9e  1      OPC=nop              
  nop                               #  54    0x603b9f  1      OPC=nop              
.L_603ba0:                          #        0x603ba0  0      OPC=<label>          
  movl 0x601280(%rcx,%rdx,4), %esi  #  55    0x603ba0  7      OPC=movl_r32_m32     
  movl 0x601880(%rcx,%rdx,4), %edi  #  56    0x603ba7  7      OPC=movl_r32_m32     
  addl %esi, %edi                   #  57    0x603bae  2      OPC=addl_r32_r32     
  movl %edi, 0x601084(%rcx,%rdx,4)  #  58    0x603bb0  7      OPC=movl_m32_r32     
  addl 0x601480(%rcx,%rdx,4), %esi  #  59    0x603bb7  7      OPC=addl_r32_m32     
  movl %esi, 0x601080(%rcx,%rdx,4)  #  60    0x603bbe  7      OPC=movl_m32_r32     
  incq %rdx                         #  61    0x603bc5  3      OPC=incq_r64         
  cmpl %edx, %eax                   #  62    0x603bc8  2      OPC=cmpl_r32_r32     
  jne .L_603ba0                     #  63    0x603bca  2      OPC=jne_label        
.L_603bcc:                          #        0x603bcc  0      OPC=<label>          
  xorl %eax, %eax                   #  64    0x603bcc  2      OPC=xorl_r32_r32     
  retq                              #  65    0x603bce  1      OPC=retq             
  nop                               #  66    0x603bcf  1      OPC=nop              
                                                                                   
.size s2244, .-s2244

