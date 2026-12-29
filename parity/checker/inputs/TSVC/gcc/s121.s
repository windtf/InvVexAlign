  .text
  .globl s121
  .type s121, @function

#! file-offset 0x3500
#! rip-offset  0x603500
#! capacity    208 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.s121:                          #        0x603500  0      OPC=<label>          
  leal (,%rdi,8), %edx          #  1     0x603500  7      OPC=leal_r32_m16     
  leal -0x1(%rdx), %esi         #  2     0x603507  3      OPC=leal_r32_m16     
  testl %esi, %esi              #  3     0x60350a  2      OPC=testl_r32_r32    
  jle .L_6035b7                 #  4     0x60350c  6      OPC=jle_label_1      
  leal -0x5(%rdx), %ecx         #  5     0x603512  3      OPC=leal_r32_m16     
  subl $0x2, %edx               #  6     0x603515  3      OPC=subl_r32_imm8    
  shrl $0x2, %ecx               #  7     0x603518  3      OPC=shrl_r32_imm8    
  addl $0x1, %ecx               #  8     0x60351b  3      OPC=addl_r32_imm8    
  cmpl $0x2, %edx               #  9     0x60351e  3      OPC=cmpl_r32_imm8    
  leal (,%rcx,4), %eax          #  10    0x603521  7      OPC=leal_r32_m16     
  jbe .L_6035c0                 #  11    0x603528  6      OPC=jbe_label_1      
  xorl %edx, %edx               #  12    0x60352e  2      OPC=xorl_r32_r32     
  xorl %edi, %edi               #  13    0x603530  2      OPC=xorl_r32_r32     
.L_603532:                      #        0x603532  0      OPC=<label>          
  movdqu 0x601084(%rdx), %xmm0  #  14    0x603532  8      OPC=movdqu_xmm_m128  
  addl $0x1, %edi               #  15    0x60353a  3      OPC=addl_r32_imm8    
  addq $0x10, %rdx              #  16    0x60353d  4      OPC=addq_r64_imm8    
  paddd 0x601270(%rdx), %xmm0   #  17    0x603541  8      OPC=paddd_xmm_m128   
  movaps %xmm0, 0x601070(%rdx)  #  18    0x603549  7      OPC=movaps_m128_xmm  
  cmpl %edi, %ecx               #  19    0x603550  2      OPC=cmpl_r32_r32     
  ja .L_603532                  #  20    0x603552  2      OPC=ja_label         
  cmpl %eax, %esi               #  21    0x603554  2      OPC=cmpl_r32_r32     
  je .L_6035b7                  #  22    0x603556  2      OPC=je_label         
.L_603558:                      #        0x603558  0      OPC=<label>          
  leal 0x1(%rax), %edi          #  23    0x603558  3      OPC=leal_r32_m16     
  movslq %eax, %r8              #  24    0x60355b  3      OPC=movslq_r64_r32   
  movl 0x601280(,%r8,4), %ecx   #  25    0x60355e  8      OPC=movl_r32_m32     
  movslq %edi, %rdx             #  26    0x603566  3      OPC=movslq_r64_r32   
  addl 0x601080(,%rdx,4), %ecx  #  27    0x603569  7      OPC=addl_r32_m32     
  cmpl %edi, %esi               #  28    0x603570  2      OPC=cmpl_r32_r32     
  movl %ecx, 0x601080(,%r8,4)   #  29    0x603572  8      OPC=movl_m32_r32     
  jle .L_6035b7                 #  30    0x60357a  2      OPC=jle_label        
  leal 0x2(%rax), %r8d          #  31    0x60357c  4      OPC=leal_r32_m16     
  movl 0x601280(,%rdx,4), %ecx  #  32    0x603580  7      OPC=movl_r32_m32     
  movslq %r8d, %rdi             #  33    0x603587  3      OPC=movslq_r64_r32   
  addl 0x601080(,%rdi,4), %ecx  #  34    0x60358a  7      OPC=addl_r32_m32     
  cmpl %r8d, %esi               #  35    0x603591  3      OPC=cmpl_r32_r32     
  movl %ecx, 0x601080(,%rdx,4)  #  36    0x603594  7      OPC=movl_m32_r32     
  jle .L_6035b7                 #  37    0x60359b  2      OPC=jle_label        
  addl $0x3, %eax               #  38    0x60359d  3      OPC=addl_r32_imm8    
  movl 0x601280(,%rdi,4), %edx  #  39    0x6035a0  7      OPC=movl_r32_m32     
  cltq                          #  40    0x6035a7  2      OPC=cltq             
  addl 0x601080(,%rax,4), %edx  #  41    0x6035a9  7      OPC=addl_r32_m32     
  movl %edx, 0x601080(,%rdi,4)  #  42    0x6035b0  7      OPC=movl_m32_r32     
.L_6035b7:                      #        0x6035b7  0      OPC=<label>          
  xorl %eax, %eax               #  43    0x6035b7  2      OPC=xorl_r32_r32     
  retq                          #  44    0x6035b9  1      OPC=retq             
  nop                           #  45    0x6035ba  1      OPC=nop              
  nop                           #  46    0x6035bb  1      OPC=nop              
  nop                           #  47    0x6035bc  1      OPC=nop              
  nop                           #  48    0x6035bd  1      OPC=nop              
  nop                           #  49    0x6035be  1      OPC=nop              
  nop                           #  50    0x6035bf  1      OPC=nop              
.L_6035c0:                      #        0x6035c0  0      OPC=<label>          
  xorl %eax, %eax               #  51    0x6035c0  2      OPC=xorl_r32_r32     
  jmpq .L_603558                #  52    0x6035c2  2      OPC=jmpq_label       
  nop                           #  53    0x6035c4  1      OPC=nop              
  nop                           #  54    0x6035c5  1      OPC=nop              
  nop                           #  55    0x6035c6  1      OPC=nop              
  nop                           #  56    0x6035c7  1      OPC=nop              
  nop                           #  57    0x6035c8  1      OPC=nop              
  nop                           #  58    0x6035c9  1      OPC=nop              
  nop                           #  59    0x6035ca  1      OPC=nop              
  nop                           #  60    0x6035cb  1      OPC=nop              
  nop                           #  61    0x6035cc  1      OPC=nop              
  nop                           #  62    0x6035cd  1      OPC=nop              
  nop                           #  63    0x6035ce  1      OPC=nop              
  nop                           #  64    0x6035cf  1      OPC=nop              
                                                                               
.size s121, .-s121

