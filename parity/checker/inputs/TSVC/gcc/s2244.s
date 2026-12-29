  .text
  .globl s2244
  .type s2244, @function

#! file-offset 0x3ca0
#! rip-offset  0x603ca0
#! capacity    288 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.s2244:                         #        0x603ca0  0      OPC=<label>          
  leal (,%rdi,8), %edx          #  1     0x603ca0  7      OPC=leal_r32_m16     
  leal -0x1(%rdx), %esi         #  2     0x603ca7  3      OPC=leal_r32_m16     
  testl %esi, %esi              #  3     0x603caa  2      OPC=testl_r32_r32    
  jle .L_603da4                 #  4     0x603cac  6      OPC=jle_label_1      
  leal -0x5(%rdx), %ecx         #  5     0x603cb2  3      OPC=leal_r32_m16     
  subl $0x2, %edx               #  6     0x603cb5  3      OPC=subl_r32_imm8    
  shrl $0x2, %ecx               #  7     0x603cb8  3      OPC=shrl_r32_imm8    
  addl $0x1, %ecx               #  8     0x603cbb  3      OPC=addl_r32_imm8    
  cmpl $0x2, %edx               #  9     0x603cbe  3      OPC=cmpl_r32_imm8    
  leal (,%rcx,4), %eax          #  10    0x603cc1  7      OPC=leal_r32_m16     
  jbe .L_603db0                 #  11    0x603cc8  6      OPC=jbe_label_1      
  xorl %edx, %edx               #  12    0x603cce  2      OPC=xorl_r32_r32     
  xorl %edi, %edi               #  13    0x603cd0  2      OPC=xorl_r32_r32     
.L_603cd2:                      #        0x603cd2  0      OPC=<label>          
  movdqa 0x601280(%rdx), %xmm0  #  14    0x603cd2  8      OPC=movdqa_xmm_m128  
  addl $0x1, %edi               #  15    0x603cda  3      OPC=addl_r32_imm8    
  addq $0x10, %rdx              #  16    0x603cdd  4      OPC=addq_r64_imm8    
  movdqa 0x601870(%rdx), %xmm1  #  17    0x603ce1  8      OPC=movdqa_xmm_m128  
  paddd %xmm0, %xmm1            #  18    0x603ce9  4      OPC=paddd_xmm_xmm    
  paddd 0x601470(%rdx), %xmm0   #  19    0x603ced  8      OPC=paddd_xmm_m128   
  movups %xmm1, 0x601074(%rdx)  #  20    0x603cf5  7      OPC=movups_m128_xmm  
  movaps %xmm0, 0x601070(%rdx)  #  21    0x603cfc  7      OPC=movaps_m128_xmm  
  cmpl %edi, %ecx               #  22    0x603d03  2      OPC=cmpl_r32_r32     
  ja .L_603cd2                  #  23    0x603d05  2      OPC=ja_label         
  cmpl %esi, %eax               #  24    0x603d07  2      OPC=cmpl_r32_r32     
  je .L_603da4                  #  25    0x603d09  6      OPC=je_label_1       
.L_603d0f:                      #        0x603d0f  0      OPC=<label>          
  movslq %eax, %rcx             #  26    0x603d0f  3      OPC=movslq_r64_r32   
  leal 0x1(%rax), %r8d          #  27    0x603d12  4      OPC=leal_r32_m16     
  movl 0x601280(,%rcx,4), %edi  #  28    0x603d16  7      OPC=movl_r32_m32     
  movl 0x601880(,%rcx,4), %r9d  #  29    0x603d1d  8      OPC=movl_r32_m32     
  movslq %r8d, %rdx             #  30    0x603d25  3      OPC=movslq_r64_r32   
  addl %edi, %r9d               #  31    0x603d28  3      OPC=addl_r32_r32     
  addl 0x601480(,%rcx,4), %edi  #  32    0x603d2b  7      OPC=addl_r32_m32     
  cmpl %r8d, %esi               #  33    0x603d32  3      OPC=cmpl_r32_r32     
  movl %r9d, 0x601080(,%rdx,4)  #  34    0x603d35  8      OPC=movl_m32_r32     
  movl %edi, 0x601080(,%rcx,4)  #  35    0x603d3d  7      OPC=movl_m32_r32     
  jle .L_603da4                 #  36    0x603d44  2      OPC=jle_label        
  movl 0x601280(,%rdx,4), %edi  #  37    0x603d46  7      OPC=movl_r32_m32     
  movl 0x601880(,%rdx,4), %r9d  #  38    0x603d4d  8      OPC=movl_r32_m32     
  leal 0x2(%rax), %r8d          #  39    0x603d55  4      OPC=leal_r32_m16     
  movslq %r8d, %rcx             #  40    0x603d59  3      OPC=movslq_r64_r32   
  addl %edi, %r9d               #  41    0x603d5c  3      OPC=addl_r32_r32     
  addl 0x601480(,%rdx,4), %edi  #  42    0x603d5f  7      OPC=addl_r32_m32     
  cmpl %r8d, %esi               #  43    0x603d66  3      OPC=cmpl_r32_r32     
  movl %r9d, 0x601080(,%rcx,4)  #  44    0x603d69  8      OPC=movl_m32_r32     
  movl %edi, 0x601080(,%rdx,4)  #  45    0x603d71  7      OPC=movl_m32_r32     
  jle .L_603da4                 #  46    0x603d78  2      OPC=jle_label        
  movl 0x601280(,%rcx,4), %edx  #  47    0x603d7a  7      OPC=movl_r32_m32     
  movl 0x601880(,%rcx,4), %esi  #  48    0x603d81  7      OPC=movl_r32_m32     
  addl $0x3, %eax               #  49    0x603d88  3      OPC=addl_r32_imm8    
  cltq                          #  50    0x603d8b  2      OPC=cltq             
  addl %edx, %esi               #  51    0x603d8d  2      OPC=addl_r32_r32     
  addl 0x601480(,%rcx,4), %edx  #  52    0x603d8f  7      OPC=addl_r32_m32     
  movl %esi, 0x601080(,%rax,4)  #  53    0x603d96  7      OPC=movl_m32_r32     
  movl %edx, 0x601080(,%rcx,4)  #  54    0x603d9d  7      OPC=movl_m32_r32     
.L_603da4:                      #        0x603da4  0      OPC=<label>          
  xorl %eax, %eax               #  55    0x603da4  2      OPC=xorl_r32_r32     
  retq                          #  56    0x603da6  1      OPC=retq             
  nop                           #  57    0x603da7  1      OPC=nop              
  nop                           #  58    0x603da8  1      OPC=nop              
  nop                           #  59    0x603da9  1      OPC=nop              
  nop                           #  60    0x603daa  1      OPC=nop              
  nop                           #  61    0x603dab  1      OPC=nop              
  nop                           #  62    0x603dac  1      OPC=nop              
  nop                           #  63    0x603dad  1      OPC=nop              
  nop                           #  64    0x603dae  1      OPC=nop              
  nop                           #  65    0x603daf  1      OPC=nop              
.L_603db0:                      #        0x603db0  0      OPC=<label>          
  xorl %eax, %eax               #  66    0x603db0  2      OPC=xorl_r32_r32     
  jmpq .L_603d0f                #  67    0x603db2  5      OPC=jmpq_label_1     
  nop                           #  68    0x603db7  1      OPC=nop              
  nop                           #  69    0x603db8  1      OPC=nop              
  nop                           #  70    0x603db9  1      OPC=nop              
  nop                           #  71    0x603dba  1      OPC=nop              
  nop                           #  72    0x603dbb  1      OPC=nop              
  nop                           #  73    0x603dbc  1      OPC=nop              
  nop                           #  74    0x603dbd  1      OPC=nop              
  nop                           #  75    0x603dbe  1      OPC=nop              
  nop                           #  76    0x603dbf  1      OPC=nop              
                                                                               
.size s2244, .-s2244

