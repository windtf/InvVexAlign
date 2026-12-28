  .text
  .globl s173
  .type s173, @function

#! file-offset 0x3a70
#! rip-offset  0x603a70
#! capacity    160 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.s173:                          #        0x603a70  0      OPC=<label>          
  leal (,%rdi,4), %esi          #  1     0x603a70  7      OPC=leal_r32_m16     
  testl %esi, %esi              #  2     0x603a77  2      OPC=testl_r32_r32    
  jle .L_603ac7                 #  3     0x603a79  2      OPC=jle_label        
  movslq %esi, %rax             #  4     0x603a7b  3      OPC=movslq_r64_r32   
  leaq 0x601080(,%rax,4), %rdi  #  5     0x603a7e  8      OPC=leaq_r64_m16     
  cmpq $0x601090, %rdi          #  6     0x603a86  7      OPC=cmpq_r64_imm32   
  jb .L_603ad0                  #  7     0x603a8d  2      OPC=jb_label         
  cmpl $0x5, %esi               #  8     0x603a8f  3      OPC=cmpl_r32_imm8    
  jbe .L_603ad0                 #  9     0x603a92  2      OPC=jbe_label        
  subl $0x4, %esi               #  10    0x603a94  3      OPC=subl_r32_imm8    
  xorl %eax, %eax               #  11    0x603a97  2      OPC=xorl_r32_r32     
  xorl %edx, %edx               #  12    0x603a99  2      OPC=xorl_r32_r32     
  shrl $0x2, %esi               #  13    0x603a9b  3      OPC=shrl_r32_imm8    
  leal 0x1(%rsi), %ecx          #  14    0x603a9e  3      OPC=leal_r32_m16     
  nop                           #  15    0x603aa1  1      OPC=nop              
  nop                           #  16    0x603aa2  1      OPC=nop              
  nop                           #  17    0x603aa3  1      OPC=nop              
  nop                           #  18    0x603aa4  1      OPC=nop              
  nop                           #  19    0x603aa5  1      OPC=nop              
  nop                           #  20    0x603aa6  1      OPC=nop              
  nop                           #  21    0x603aa7  1      OPC=nop              
.L_603aa8:                      #        0x603aa8  0      OPC=<label>          
  movdqa 0x601080(%rax), %xmm0  #  22    0x603aa8  8      OPC=movdqa_xmm_m128  
  addl $0x1, %edx               #  23    0x603ab0  3      OPC=addl_r32_imm8    
  paddd 0x601280(%rax), %xmm0   #  24    0x603ab3  8      OPC=paddd_xmm_m128   
  movaps %xmm0, (%rdi,%rax,1)   #  25    0x603abb  4      OPC=movaps_m128_xmm  
  addq $0x10, %rax              #  26    0x603abf  4      OPC=addq_r64_imm8    
  cmpl %ecx, %edx               #  27    0x603ac3  2      OPC=cmpl_r32_r32     
  jb .L_603aa8                  #  28    0x603ac5  2      OPC=jb_label         
.L_603ac7:                      #        0x603ac7  0      OPC=<label>          
  xorl %eax, %eax               #  29    0x603ac7  2      OPC=xorl_r32_r32     
  retq                          #  30    0x603ac9  1      OPC=retq             
  nop                           #  31    0x603aca  1      OPC=nop              
  nop                           #  32    0x603acb  1      OPC=nop              
  nop                           #  33    0x603acc  1      OPC=nop              
  nop                           #  34    0x603acd  1      OPC=nop              
  nop                           #  35    0x603ace  1      OPC=nop              
  nop                           #  36    0x603acf  1      OPC=nop              
.L_603ad0:                      #        0x603ad0  0      OPC=<label>          
  leal -0x1(%rsi), %edi         #  37    0x603ad0  3      OPC=leal_r32_m16     
  xorl %eax, %eax               #  38    0x603ad3  2      OPC=xorl_r32_r32     
  addq $0x1, %rdi               #  39    0x603ad5  4      OPC=addq_r64_imm8    
  nop                           #  40    0x603ad9  1      OPC=nop              
  nop                           #  41    0x603ada  1      OPC=nop              
  nop                           #  42    0x603adb  1      OPC=nop              
  nop                           #  43    0x603adc  1      OPC=nop              
  nop                           #  44    0x603add  1      OPC=nop              
  nop                           #  45    0x603ade  1      OPC=nop              
  nop                           #  46    0x603adf  1      OPC=nop              
.L_603ae0:                      #        0x603ae0  0      OPC=<label>          
  movl 0x601280(,%rax,4), %ecx  #  47    0x603ae0  7      OPC=movl_r32_m32     
  addl 0x601080(,%rax,4), %ecx  #  48    0x603ae7  7      OPC=addl_r32_m32     
  leal (%rsi,%rax,1), %edx      #  49    0x603aee  3      OPC=leal_r32_m16     
  addq $0x1, %rax               #  50    0x603af1  4      OPC=addq_r64_imm8    
  movslq %edx, %rdx             #  51    0x603af5  3      OPC=movslq_r64_r32   
  cmpq %rdi, %rax               #  52    0x603af8  3      OPC=cmpq_r64_r64     
  movl %ecx, 0x601080(,%rdx,4)  #  53    0x603afb  7      OPC=movl_m32_r32     
  jne .L_603ae0                 #  54    0x603b02  2      OPC=jne_label        
  xorl %eax, %eax               #  55    0x603b04  2      OPC=xorl_r32_r32     
  retq                          #  56    0x603b06  1      OPC=retq             
  nop                           #  57    0x603b07  1      OPC=nop              
  nop                           #  58    0x603b08  1      OPC=nop              
  nop                           #  59    0x603b09  1      OPC=nop              
  nop                           #  60    0x603b0a  1      OPC=nop              
  nop                           #  61    0x603b0b  1      OPC=nop              
  nop                           #  62    0x603b0c  1      OPC=nop              
  nop                           #  63    0x603b0d  1      OPC=nop              
  nop                           #  64    0x603b0e  1      OPC=nop              
  nop                           #  65    0x603b0f  1      OPC=nop              
                                                                               
.size s173, .-s173

