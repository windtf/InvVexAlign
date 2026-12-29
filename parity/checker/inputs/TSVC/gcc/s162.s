  .text
  .globl s162
  .type s162, @function

#! file-offset 0x3980
#! rip-offset  0x603980
#! capacity    240 bytes

# Text                           #  Line  RIP       Bytes  Opcode               
.s162:                           #        0x603980  0      OPC=<label>          
  leal (,%rdi,8), %edx           #  1     0x603980  7      OPC=leal_r32_m16     
  leal -0x1(%rdx), %esi          #  2     0x603987  3      OPC=leal_r32_m16     
  testl %esi, %esi               #  3     0x60398a  2      OPC=testl_r32_r32    
  jle .L_603a5c                  #  4     0x60398c  6      OPC=jle_label_1      
  leal -0x5(%rdx), %ecx          #  5     0x603992  3      OPC=leal_r32_m16     
  subl $0x2, %edx                #  6     0x603995  3      OPC=subl_r32_imm8    
  shrl $0x2, %ecx                #  7     0x603998  3      OPC=shrl_r32_imm8    
  addl $0x1, %ecx                #  8     0x60399b  3      OPC=addl_r32_imm8    
  cmpl $0x2, %edx                #  9     0x60399e  3      OPC=cmpl_r32_imm8    
  leal (,%rcx,4), %eax           #  10    0x6039a1  7      OPC=leal_r32_m16     
  jbe .L_603a60                  #  11    0x6039a8  6      OPC=jbe_label_1      
  xorl %edx, %edx                #  12    0x6039ae  2      OPC=xorl_r32_r32     
  xorl %edi, %edi                #  13    0x6039b0  2      OPC=xorl_r32_r32     
.L_6039b2:                       #        0x6039b2  0      OPC=<label>          
  movdqu 0x601084(%rdx), %xmm1   #  14    0x6039b2  8      OPC=movdqu_xmm_m128  
  addl $0x1, %edi                #  15    0x6039ba  3      OPC=addl_r32_imm8    
  addq $0x10, %rdx               #  16    0x6039bd  4      OPC=addq_r64_imm8    
  movdqa 0x601270(%rdx), %xmm0   #  17    0x6039c1  8      OPC=movdqa_xmm_m128  
  pmulld 0x601470(%rdx), %xmm0   #  18    0x6039c9  9      OPC=pmulld_xmm_m128  
  paddd %xmm1, %xmm0             #  19    0x6039d2  4      OPC=paddd_xmm_xmm    
  movaps %xmm0, 0x601070(%rdx)   #  20    0x6039d6  7      OPC=movaps_m128_xmm  
  cmpl %edi, %ecx                #  21    0x6039dd  2      OPC=cmpl_r32_r32     
  ja .L_6039b2                   #  22    0x6039df  2      OPC=ja_label         
  cmpl %esi, %eax                #  23    0x6039e1  2      OPC=cmpl_r32_r32     
  je .L_603a5c                   #  24    0x6039e3  2      OPC=je_label         
.L_6039e5:                       #        0x6039e5  0      OPC=<label>          
  movslq %eax, %rdi              #  25    0x6039e5  3      OPC=movslq_r64_r32   
  leal 0x1(%rax), %r8d           #  26    0x6039e8  4      OPC=leal_r32_m16     
  movl 0x601280(,%rdi,4), %edx   #  27    0x6039ec  7      OPC=movl_r32_m32     
  imull 0x601480(,%rdi,4), %edx  #  28    0x6039f3  8      OPC=imull_r32_m32    
  movslq %r8d, %rcx              #  29    0x6039fb  3      OPC=movslq_r64_r32   
  addl 0x601080(,%rcx,4), %edx   #  30    0x6039fe  7      OPC=addl_r32_m32     
  cmpl %r8d, %esi                #  31    0x603a05  3      OPC=cmpl_r32_r32     
  movl %edx, 0x601080(,%rdi,4)   #  32    0x603a08  7      OPC=movl_m32_r32     
  jle .L_603a5c                  #  33    0x603a0f  2      OPC=jle_label        
  leal 0x2(%rax), %r8d           #  34    0x603a11  4      OPC=leal_r32_m16     
  movl 0x601280(,%rcx,4), %edx   #  35    0x603a15  7      OPC=movl_r32_m32     
  imull 0x601480(,%rcx,4), %edx  #  36    0x603a1c  8      OPC=imull_r32_m32    
  movslq %r8d, %rdi              #  37    0x603a24  3      OPC=movslq_r64_r32   
  addl 0x601080(,%rdi,4), %edx   #  38    0x603a27  7      OPC=addl_r32_m32     
  cmpl %r8d, %esi                #  39    0x603a2e  3      OPC=cmpl_r32_r32     
  movl %edx, 0x601080(,%rcx,4)   #  40    0x603a31  7      OPC=movl_m32_r32     
  jle .L_603a5c                  #  41    0x603a38  2      OPC=jle_label        
  movl 0x601280(,%rdi,4), %edx   #  42    0x603a3a  7      OPC=movl_r32_m32     
  addl $0x3, %eax                #  43    0x603a41  3      OPC=addl_r32_imm8    
  imull 0x601480(,%rdi,4), %edx  #  44    0x603a44  8      OPC=imull_r32_m32    
  cltq                           #  45    0x603a4c  2      OPC=cltq             
  addl 0x601080(,%rax,4), %edx   #  46    0x603a4e  7      OPC=addl_r32_m32     
  movl %edx, 0x601080(,%rdi,4)   #  47    0x603a55  7      OPC=movl_m32_r32     
.L_603a5c:                       #        0x603a5c  0      OPC=<label>          
  xorl %eax, %eax                #  48    0x603a5c  2      OPC=xorl_r32_r32     
  retq                           #  49    0x603a5e  1      OPC=retq             
  nop                            #  50    0x603a5f  1      OPC=nop              
.L_603a60:                       #        0x603a60  0      OPC=<label>          
  xorl %eax, %eax                #  51    0x603a60  2      OPC=xorl_r32_r32     
  jmpq .L_6039e5                 #  52    0x603a62  5      OPC=jmpq_label_1     
  nop                            #  53    0x603a67  1      OPC=nop              
  nop                            #  54    0x603a68  1      OPC=nop              
  nop                            #  55    0x603a69  1      OPC=nop              
  nop                            #  56    0x603a6a  1      OPC=nop              
  nop                            #  57    0x603a6b  1      OPC=nop              
  nop                            #  58    0x603a6c  1      OPC=nop              
  nop                            #  59    0x603a6d  1      OPC=nop              
  nop                            #  60    0x603a6e  1      OPC=nop              
  nop                            #  61    0x603a6f  1      OPC=nop              
                                                                                
.size s162, .-s162

