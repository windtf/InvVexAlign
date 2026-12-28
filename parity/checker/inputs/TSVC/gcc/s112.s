  .text
  .globl s112
  .type s112, @function

#! file-offset 0x31a0
#! rip-offset  0x6031a0
#! capacity    240 bytes

# Text                                #  Line  RIP       Bytes  Opcode                    
.s112:                                #        0x6031a0  0      OPC=<label>               
  leal (,%rdi,8), %eax                #  1     0x6031a0  7      OPC=leal_r32_m16          
  leal -0x1(%rax), %edx               #  2     0x6031a7  3      OPC=leal_r32_m16          
  testl %edx, %edx                    #  3     0x6031aa  2      OPC=testl_r32_r32         
  jle .L_60327f                       #  4     0x6031ac  6      OPC=jle_label_1           
  leal -0x5(%rax), %ecx               #  5     0x6031b2  3      OPC=leal_r32_m16          
  leal -0x2(%rax), %esi               #  6     0x6031b5  3      OPC=leal_r32_m16          
  movl %edx, %r9d                     #  7     0x6031b8  3      OPC=movl_r32_r32          
  shrl $0x2, %ecx                     #  8     0x6031bb  3      OPC=shrl_r32_imm8         
  addl $0x1, %ecx                     #  9     0x6031be  3      OPC=addl_r32_imm8         
  cmpl $0x2, %esi                     #  10    0x6031c1  3      OPC=cmpl_r32_imm8         
  leal (,%rcx,4), %edi                #  11    0x6031c4  7      OPC=leal_r32_m16          
  jbe .L_603223                       #  12    0x6031cb  2      OPC=jbe_label             
  cltq                                #  13    0x6031cd  2      OPC=cltq                  
  xorl %esi, %esi                     #  14    0x6031cf  2      OPC=xorl_r32_r32          
  xorl %r8d, %r8d                     #  15    0x6031d1  3      OPC=xorl_r32_r32          
  shlq $0x2, %rax                     #  16    0x6031d4  4      OPC=shlq_r64_imm8         
  leaq 0x60106c(%rax), %r11           #  17    0x6031d8  7      OPC=leaq_r64_m16          
  subq $0x10, %rax                    #  18    0x6031df  4      OPC=subq_r64_imm8         
  leaq 0x601280(%rax), %r10           #  19    0x6031e3  7      OPC=leaq_r64_m16          
  addq $0x601080, %rax                #  20    0x6031ea  6      OPC=addq_rax_imm32        
.L_6031f0:                            #        0x6031f0  0      OPC=<label>               
  movdqu (%r11,%rsi,1), %xmm0         #  21    0x6031f0  6      OPC=movdqu_xmm_m128       
  addl $0x1, %r8d                     #  22    0x6031f6  4      OPC=addl_r32_imm8         
  pshufd $0x1b, %xmm0, %xmm1          #  23    0x6031fa  5      OPC=pshufd_xmm_xmm_imm8   
  pshufd $0x1b, (%r10,%rsi,1), %xmm0  #  24    0x6031ff  7      OPC=pshufd_xmm_m128_imm8  
  paddd %xmm1, %xmm0                  #  25    0x603206  4      OPC=paddd_xmm_xmm         
  pshufd $0x1b, %xmm0, %xmm0          #  26    0x60320a  5      OPC=pshufd_xmm_xmm_imm8   
  movaps %xmm0, (%rax,%rsi,1)         #  27    0x60320f  4      OPC=movaps_m128_xmm       
  subq $0x10, %rsi                    #  28    0x603213  4      OPC=subq_r64_imm8         
  cmpl %r8d, %ecx                     #  29    0x603217  3      OPC=cmpl_r32_r32          
  ja .L_6031f0                        #  30    0x60321a  2      OPC=ja_label              
  subl %edi, %edx                     #  31    0x60321c  2      OPC=subl_r32_r32          
  cmpl %edi, %r9d                     #  32    0x60321e  3      OPC=cmpl_r32_r32          
  je .L_60327f                        #  33    0x603221  2      OPC=je_label              
.L_603223:                            #        0x603223  0      OPC=<label>               
  leal -0x1(%rdx), %esi               #  34    0x603223  3      OPC=leal_r32_m16          
  movslq %edx, %rdi                   #  35    0x603226  3      OPC=movslq_r64_r32        
  movl 0x601280(,%rdi,4), %ecx        #  36    0x603229  7      OPC=movl_r32_m32          
  movslq %esi, %rax                   #  37    0x603230  3      OPC=movslq_r64_r32        
  addl 0x601080(,%rax,4), %ecx        #  38    0x603233  7      OPC=addl_r32_m32          
  testl %esi, %esi                    #  39    0x60323a  2      OPC=testl_r32_r32         
  movl %ecx, 0x601080(,%rdi,4)        #  40    0x60323c  7      OPC=movl_m32_r32          
  jle .L_60327f                       #  41    0x603243  2      OPC=jle_label             
  leal -0x2(%rdx), %edi               #  42    0x603245  3      OPC=leal_r32_m16          
  movl 0x601280(,%rax,4), %ecx        #  43    0x603248  7      OPC=movl_r32_m32          
  movslq %edi, %rsi                   #  44    0x60324f  3      OPC=movslq_r64_r32        
  addl 0x601080(,%rsi,4), %ecx        #  45    0x603252  7      OPC=addl_r32_m32          
  testl %edi, %edi                    #  46    0x603259  2      OPC=testl_r32_r32         
  movl %ecx, 0x601080(,%rax,4)        #  47    0x60325b  7      OPC=movl_m32_r32          
  je .L_60327f                        #  48    0x603262  2      OPC=je_label              
  subl $0x3, %edx                     #  49    0x603264  3      OPC=subl_r32_imm8         
  movl 0x601280(,%rsi,4), %eax        #  50    0x603267  7      OPC=movl_r32_m32          
  movslq %edx, %rdx                   #  51    0x60326e  3      OPC=movslq_r64_r32        
  addl 0x601080(,%rdx,4), %eax        #  52    0x603271  7      OPC=addl_r32_m32          
  movl %eax, 0x601080(,%rsi,4)        #  53    0x603278  7      OPC=movl_m32_r32          
.L_60327f:                            #        0x60327f  0      OPC=<label>               
  xorl %eax, %eax                     #  54    0x60327f  2      OPC=xorl_r32_r32          
  retq                                #  55    0x603281  1      OPC=retq                  
  nop                                 #  56    0x603282  1      OPC=nop                   
  nop                                 #  57    0x603283  1      OPC=nop                   
  nop                                 #  58    0x603284  1      OPC=nop                   
  nop                                 #  59    0x603285  1      OPC=nop                   
  nop                                 #  60    0x603286  1      OPC=nop                   
  nop                                 #  61    0x603287  1      OPC=nop                   
  nop                                 #  62    0x603288  1      OPC=nop                   
  nop                                 #  63    0x603289  1      OPC=nop                   
  nop                                 #  64    0x60328a  1      OPC=nop                   
  nop                                 #  65    0x60328b  1      OPC=nop                   
  nop                                 #  66    0x60328c  1      OPC=nop                   
  nop                                 #  67    0x60328d  1      OPC=nop                   
  nop                                 #  68    0x60328e  1      OPC=nop                   
  nop                                 #  69    0x60328f  1      OPC=nop                   
                                                                                          
.size s112, .-s112

