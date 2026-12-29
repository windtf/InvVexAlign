  .text
  .globl s1112
  .type s1112, @function

#! file-offset 0x3400
#! rip-offset  0x603400
#! capacity    208 bytes

# Text                                        #  Line  RIP       Bytes  Opcode                    
.s1112:                                       #        0x603400  0      OPC=<label>               
  testl %edi, %edi                            #  1     0x603400  2      OPC=testl_r32_r32         
  jle .L_6034c8                               #  2     0x603402  6      OPC=jle_label_1           
  leal (,%rdi,8), %eax                        #  3     0x603408  7      OPC=leal_r32_m16          
  movslq %eax, %rcx                           #  4     0x60340f  3      OPC=movslq_r64_r32        
  movl %ecx, %eax                             #  5     0x603412  2      OPC=movl_r32_r32          
  negl %eax                                   #  6     0x603414  2      OPC=negl_r32              
  cmpl $0xfffffffe, %eax                      #  7     0x603416  3      OPC=cmpl_r32_imm8         
  movl $0xffffffff, %edx                      #  8     0x603419  5      OPC=movl_r32_imm32        
  cmovgl %eax, %edx                           #  9     0x60341e  3      OPC=cmovgl_r32_r32        
  leal (%rdx,%rdi,8), %eax                    #  10    0x603421  3      OPC=leal_r32_m16          
  incq %rax                                   #  11    0x603424  3      OPC=incq_r64              
  movq $0x1fffffff8, %rsi                     #  12    0x603427  10     OPC=movq_r64_imm64        
  movq %rax, %rdi                             #  13    0x603431  3      OPC=movq_r64_r64          
  andq %rsi, %rdi                             #  14    0x603434  3      OPC=andq_r64_r64          
  xorl %edx, %edx                             #  15    0x603437  2      OPC=xorl_r32_r32          
  andq %rax, %rsi                             #  16    0x603439  3      OPC=andq_r64_r64          
  je .L_6034aa                                #  17    0x60343c  2      OPC=je_label              
  movq %rcx, %r8                              #  18    0x60343e  3      OPC=movq_r64_r64          
  subq %rdi, %r8                              #  19    0x603441  3      OPC=subq_r64_r64          
  movslq %ecx, %rcx                           #  20    0x603444  3      OPC=movslq_r64_r32        
  xorl %edi, %edi                             #  21    0x603447  2      OPC=xorl_r32_r32          
  shlq $0x2, %rcx                             #  22    0x603449  4      OPC=shlq_r64_imm8         
  movdqa -0x17d5(%rip), %xmm0                 #  23    0x60344d  8      OPC=movdqa_xmm_m128       
  nop                                         #  24    0x603455  1      OPC=nop                   
  nop                                         #  25    0x603456  1      OPC=nop                   
  nop                                         #  26    0x603457  1      OPC=nop                   
  nop                                         #  27    0x603458  1      OPC=nop                   
  nop                                         #  28    0x603459  1      OPC=nop                   
  nop                                         #  29    0x60345a  1      OPC=nop                   
  nop                                         #  30    0x60345b  1      OPC=nop                   
  nop                                         #  31    0x60345c  1      OPC=nop                   
  nop                                         #  32    0x60345d  1      OPC=nop                   
  nop                                         #  33    0x60345e  1      OPC=nop                   
  nop                                         #  34    0x60345f  1      OPC=nop                   
.L_603460:                                    #        0x603460  0      OPC=<label>               
  pshufd $0x1b, 0x601270(%rcx,%rdi,4), %xmm1  #  35    0x603460  10     OPC=pshufd_xmm_m128_imm8  
  pshufd $0x1b, 0x601260(%rcx,%rdi,4), %xmm2  #  36    0x60346a  10     OPC=pshufd_xmm_m128_imm8  
  paddd %xmm0, %xmm1                          #  37    0x603474  4      OPC=paddd_xmm_xmm         
  paddd %xmm0, %xmm2                          #  38    0x603478  4      OPC=paddd_xmm_xmm         
  pshufd $0x1b, %xmm1, %xmm1                  #  39    0x60347c  5      OPC=pshufd_xmm_xmm_imm8   
  movdqa %xmm1, 0x601070(%rcx,%rdi,4)         #  40    0x603481  9      OPC=movdqa_m128_xmm       
  pshufd $0x1b, %xmm2, %xmm1                  #  41    0x60348a  5      OPC=pshufd_xmm_xmm_imm8   
  movdqa %xmm1, 0x601060(%rcx,%rdi,4)         #  42    0x60348f  9      OPC=movdqa_m128_xmm       
  addq $0xfffffff8, %rdi                      #  43    0x603498  4      OPC=addq_r64_imm8         
  movq %rsi, %rdx                             #  44    0x60349c  3      OPC=movq_r64_r64          
  addq %rdi, %rdx                             #  45    0x60349f  3      OPC=addq_r64_r64          
  jne .L_603460                               #  46    0x6034a2  2      OPC=jne_label             
  movq %r8, %rcx                              #  47    0x6034a4  3      OPC=movq_r64_r64          
  movq %rsi, %rdx                             #  48    0x6034a7  3      OPC=movq_r64_r64          
.L_6034aa:                                    #        0x6034aa  0      OPC=<label>               
  cmpq %rdx, %rax                             #  49    0x6034aa  3      OPC=cmpq_r64_r64          
  je .L_6034c8                                #  50    0x6034ad  2      OPC=je_label              
  nop                                         #  51    0x6034af  1      OPC=nop                   
.L_6034b0:                                    #        0x6034b0  0      OPC=<label>               
  movl 0x60127c(,%rcx,4), %eax                #  52    0x6034b0  7      OPC=movl_r32_m32          
  incl %eax                                   #  53    0x6034b7  2      OPC=incl_r32              
  movl %eax, 0x60107c(,%rcx,4)                #  54    0x6034b9  7      OPC=movl_m32_r32          
  leaq -0x1(%rcx), %rcx                       #  55    0x6034c0  4      OPC=leaq_r64_m16          
  testl %ecx, %ecx                            #  56    0x6034c4  2      OPC=testl_r32_r32         
  jg .L_6034b0                                #  57    0x6034c6  2      OPC=jg_label              
.L_6034c8:                                    #        0x6034c8  0      OPC=<label>               
  xorl %eax, %eax                             #  58    0x6034c8  2      OPC=xorl_r32_r32          
  retq                                        #  59    0x6034ca  1      OPC=retq                  
  nop                                         #  60    0x6034cb  1      OPC=nop                   
  nop                                         #  61    0x6034cc  1      OPC=nop                   
  nop                                         #  62    0x6034cd  1      OPC=nop                   
  nop                                         #  63    0x6034ce  1      OPC=nop                   
  nop                                         #  64    0x6034cf  1      OPC=nop                   
                                                                                                  
.size s1112, .-s1112

