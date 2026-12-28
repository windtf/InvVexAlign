  .text
  .globl s127
  .type s127, @function

#! file-offset 0x37e0
#! rip-offset  0x6037e0
#! capacity    416 bytes

# Text                                 #  Line  RIP       Bytes  Opcode                 
.s127:                                 #        0x6037e0  0      OPC=<label>            
  leal (,%rdi,4), %edx                 #  1     0x6037e0  7      OPC=leal_r32_m16       
  leal -0x1(%rdx), %edi                #  2     0x6037e7  3      OPC=leal_r32_m16       
  testl %edi, %edi                     #  3     0x6037ea  2      OPC=testl_r32_r32      
  jle .L_60395e                        #  4     0x6037ec  6      OPC=jle_label_1        
  leal -0x5(%rdx), %ecx                #  5     0x6037f2  3      OPC=leal_r32_m16       
  subl $0x2, %edx                      #  6     0x6037f5  3      OPC=subl_r32_imm8      
  shrl $0x2, %ecx                      #  7     0x6037f8  3      OPC=shrl_r32_imm8      
  addl $0x1, %ecx                      #  8     0x6037fb  3      OPC=addl_r32_imm8      
  cmpl $0x2, %edx                      #  9     0x6037fe  3      OPC=cmpl_r32_imm8      
  leal (,%rcx,4), %eax                 #  10    0x603801  7      OPC=leal_r32_m16       
  jbe .L_603968                        #  11    0x603808  6      OPC=jbe_label_1        
  xorl %edx, %edx                      #  12    0x60380e  2      OPC=xorl_r32_r32       
  xorl %esi, %esi                      #  13    0x603810  2      OPC=xorl_r32_r32       
.L_603812:                             #        0x603812  0      OPC=<label>            
  movdqa 0x601280(%rdx), %xmm0         #  14    0x603812  8      OPC=movdqa_xmm_m128    
  addl $0x1, %esi                      #  15    0x60381a  3      OPC=addl_r32_imm8      
  movdqa 0x601680(%rdx), %xmm1         #  16    0x60381d  8      OPC=movdqa_xmm_m128    
  movdqa 0x601480(%rdx), %xmm2         #  17    0x603825  8      OPC=movdqa_xmm_m128    
  pmulld %xmm1, %xmm2                  #  18    0x60382d  5      OPC=pmulld_xmm_xmm     
  pmulld 0x601880(%rdx), %xmm1         #  19    0x603832  9      OPC=pmulld_xmm_m128    
  paddd %xmm0, %xmm2                   #  20    0x60383b  4      OPC=paddd_xmm_xmm      
  paddd %xmm1, %xmm0                   #  21    0x60383f  4      OPC=paddd_xmm_xmm      
  movdqa %xmm2, %xmm1                  #  22    0x603843  4      OPC=movdqa_xmm_xmm     
  punpckhdq %xmm0, %xmm2               #  23    0x603847  4      OPC=punpckhdq_xmm_xmm  
  punpckldq %xmm0, %xmm1               #  24    0x60384b  4      OPC=punpckldq_xmm_xmm  
  movaps %xmm2, 0x601090(%rdx,%rdx,1)  #  25    0x60384f  8      OPC=movaps_m128_xmm    
  movaps %xmm1, 0x601080(%rdx,%rdx,1)  #  26    0x603857  8      OPC=movaps_m128_xmm    
  addq $0x10, %rdx                     #  27    0x60385f  4      OPC=addq_r64_imm8      
  cmpl %esi, %ecx                      #  28    0x603863  2      OPC=cmpl_r32_r32       
  ja .L_603812                         #  29    0x603865  2      OPC=ja_label           
  cmpl %edi, %eax                      #  30    0x603867  2      OPC=cmpl_r32_r32       
  leal -0x1(%rax,%rax,1), %edx         #  31    0x603869  4      OPC=leal_r32_m16       
  je .L_60395e                         #  32    0x60386d  6      OPC=je_label_1         
.L_603873:                             #        0x603873  0      OPC=<label>            
  movslq %eax, %rsi                    #  33    0x603873  3      OPC=movslq_r64_r32     
  leal 0x1(%rdx), %r8d                 #  34    0x603876  4      OPC=leal_r32_m16       
  movl 0x601680(,%rsi,4), %ecx         #  35    0x60387a  7      OPC=movl_r32_m32       
  movl 0x601480(,%rsi,4), %r9d         #  36    0x603881  8      OPC=movl_r32_m32       
  movl 0x601280(,%rsi,4), %r10d        #  37    0x603889  8      OPC=movl_r32_m32       
  movslq %r8d, %r8                     #  38    0x603891  3      OPC=movslq_r64_r32     
  imull %ecx, %r9d                     #  39    0x603894  4      OPC=imull_r32_r32      
  imull 0x601880(,%rsi,4), %ecx        #  40    0x603898  8      OPC=imull_r32_m32      
  addl %r10d, %r9d                     #  41    0x6038a0  3      OPC=addl_r32_r32       
  movl %r9d, 0x601080(,%r8,4)          #  42    0x6038a3  8      OPC=movl_m32_r32       
  leal 0x2(%rdx), %r8d                 #  43    0x6038ab  4      OPC=leal_r32_m16       
  movslq %r8d, %r8                     #  44    0x6038af  3      OPC=movslq_r64_r32     
  addl %r10d, %ecx                     #  45    0x6038b2  3      OPC=addl_r32_r32       
  movl %ecx, 0x601080(,%r8,4)          #  46    0x6038b5  8      OPC=movl_m32_r32       
  leal 0x1(%rax), %ecx                 #  47    0x6038bd  3      OPC=leal_r32_m16       
  cmpl %edi, %ecx                      #  48    0x6038c0  2      OPC=cmpl_r32_r32       
  jge .L_60395e                        #  49    0x6038c2  6      OPC=jge_label_1        
  movslq %ecx, %rcx                    #  50    0x6038c8  3      OPC=movslq_r64_r32     
  leal 0x3(%rdx), %r8d                 #  51    0x6038cb  4      OPC=leal_r32_m16       
  addl $0x2, %eax                      #  52    0x6038cf  3      OPC=addl_r32_imm8      
  movl 0x601680(,%rcx,4), %esi         #  53    0x6038d2  7      OPC=movl_r32_m32       
  movl 0x601480(,%rcx,4), %r9d         #  54    0x6038d9  8      OPC=movl_r32_m32       
  movl 0x601280(,%rcx,4), %r10d        #  55    0x6038e1  8      OPC=movl_r32_m32       
  movslq %r8d, %r8                     #  56    0x6038e9  3      OPC=movslq_r64_r32     
  imull %esi, %r9d                     #  57    0x6038ec  4      OPC=imull_r32_r32      
  imull 0x601880(,%rcx,4), %esi        #  58    0x6038f0  8      OPC=imull_r32_m32      
  addl %r10d, %r9d                     #  59    0x6038f8  3      OPC=addl_r32_r32       
  cmpl %eax, %edi                      #  60    0x6038fb  2      OPC=cmpl_r32_r32       
  movl %r9d, 0x601080(,%r8,4)          #  61    0x6038fd  8      OPC=movl_m32_r32       
  leal 0x4(%rdx), %r8d                 #  62    0x603905  4      OPC=leal_r32_m16       
  movslq %r8d, %r8                     #  63    0x603909  3      OPC=movslq_r64_r32     
  leal (%r10,%rsi,1), %ecx             #  64    0x60390c  4      OPC=leal_r32_m16       
  movl %ecx, 0x601080(,%r8,4)          #  65    0x603910  8      OPC=movl_m32_r32       
  jle .L_60395e                        #  66    0x603918  2      OPC=jle_label          
  cltq                                 #  67    0x60391a  2      OPC=cltq               
  leal 0x5(%rdx), %esi                 #  68    0x60391c  3      OPC=leal_r32_m16       
  addl $0x6, %edx                      #  69    0x60391f  3      OPC=addl_r32_imm8      
  movl 0x601680(,%rax,4), %ecx         #  70    0x603922  7      OPC=movl_r32_m32       
  movl 0x601480(,%rax,4), %edi         #  71    0x603929  7      OPC=movl_r32_m32       
  movslq %edx, %rdx                    #  72    0x603930  3      OPC=movslq_r64_r32     
  movl 0x601280(,%rax,4), %r8d         #  73    0x603933  8      OPC=movl_r32_m32       
  movslq %esi, %rsi                    #  74    0x60393b  3      OPC=movslq_r64_r32     
  imull %ecx, %edi                     #  75    0x60393e  3      OPC=imull_r32_r32      
  imull 0x601880(,%rax,4), %ecx        #  76    0x603941  8      OPC=imull_r32_m32      
  addl %r8d, %edi                      #  77    0x603949  3      OPC=addl_r32_r32       
  movl %edi, 0x601080(,%rsi,4)         #  78    0x60394c  7      OPC=movl_m32_r32       
  leal (%r8,%rcx,1), %eax              #  79    0x603953  4      OPC=leal_r32_m16       
  movl %eax, 0x601080(,%rdx,4)         #  80    0x603957  7      OPC=movl_m32_r32       
.L_60395e:                             #        0x60395e  0      OPC=<label>            
  xorl %eax, %eax                      #  81    0x60395e  2      OPC=xorl_r32_r32       
  retq                                 #  82    0x603960  1      OPC=retq               
  nop                                  #  83    0x603961  1      OPC=nop                
  nop                                  #  84    0x603962  1      OPC=nop                
  nop                                  #  85    0x603963  1      OPC=nop                
  nop                                  #  86    0x603964  1      OPC=nop                
  nop                                  #  87    0x603965  1      OPC=nop                
  nop                                  #  88    0x603966  1      OPC=nop                
  nop                                  #  89    0x603967  1      OPC=nop                
.L_603968:                             #        0x603968  0      OPC=<label>            
  xorl %eax, %eax                      #  90    0x603968  2      OPC=xorl_r32_r32       
  movl $0xffffffff, %edx               #  91    0x60396a  5      OPC=movl_r32_imm32     
  jmpq .L_603873                       #  92    0x60396f  5      OPC=jmpq_label_1       
  nop                                  #  93    0x603974  1      OPC=nop                
  nop                                  #  94    0x603975  1      OPC=nop                
  nop                                  #  95    0x603976  1      OPC=nop                
  nop                                  #  96    0x603977  1      OPC=nop                
  nop                                  #  97    0x603978  1      OPC=nop                
  nop                                  #  98    0x603979  1      OPC=nop                
  nop                                  #  99    0x60397a  1      OPC=nop                
  nop                                  #  100   0x60397b  1      OPC=nop                
  nop                                  #  101   0x60397c  1      OPC=nop                
  nop                                  #  102   0x60397d  1      OPC=nop                
  nop                                  #  103   0x60397e  1      OPC=nop                
  nop                                  #  104   0x60397f  1      OPC=nop                
                                                                                        
.size s127, .-s127

