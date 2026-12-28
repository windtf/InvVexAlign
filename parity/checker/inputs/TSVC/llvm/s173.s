  .text
  .globl s173
  .type s173, @function

#! file-offset 0x3780
#! rip-offset  0x603780
#! capacity    272 bytes

# Text                                 #  Line  RIP       Bytes  Opcode               
.s173:                                 #        0x603780  0      OPC=<label>          
  pushq %r14                           #  1     0x603780  2      OPC=pushq_r64_1      
  pushq %rbx                           #  2     0x603782  1      OPC=pushq_r64_1      
  testl %edi, %edi                     #  3     0x603783  2      OPC=testl_r32_r32    
  jle .L_60387b                        #  4     0x603785  6      OPC=jle_label_1      
  leal (,%rdi,4), %eax                 #  5     0x60378b  7      OPC=leal_r32_m16     
  leal -0x1(,%rdi,4), %ecx             #  6     0x603792  7      OPC=leal_r32_m16     
  leaq 0x1(%rcx), %rdi                 #  7     0x603799  4      OPC=leaq_r64_m16     
  xorl %esi, %esi                      #  8     0x60379d  2      OPC=xorl_r32_r32     
  cmpl $0x1, %eax                      #  9     0x60379f  3      OPC=cmpl_r32_imm8    
  movl $0x1, %edx                      #  10    0x6037a2  5      OPC=movl_r32_imm32   
  cmovgq %rdi, %rdx                    #  11    0x6037a7  4      OPC=cmovgq_r64_r64   
  movslq %eax, %r8                     #  12    0x6037ab  3      OPC=movslq_r64_r32   
  cmovleq %rsi, %rcx                   #  13    0x6037ae  4      OPC=cmovleq_r64_r64  
  movq %rdx, %rdi                      #  14    0x6037b2  3      OPC=movq_r64_r64     
  andq $0xfffffffc, %rdi               #  15    0x6037b5  4      OPC=andq_r64_imm8    
  je .L_603847                         #  16    0x6037b9  6      OPC=je_label_1       
  leaq (%r8,%rcx,1), %r9               #  17    0x6037bf  4      OPC=leaq_r64_m16     
  leaq 0x601080(,%r8,4), %r10          #  18    0x6037c3  8      OPC=leaq_r64_m16     
  leaq 0x601080(,%r9,4), %rsi          #  19    0x6037cb  8      OPC=leaq_r64_m16     
  leaq 0x601280(,%rcx,4), %r11         #  20    0x6037d3  8      OPC=leaq_r64_m16     
  movl $0x601280, %r9d                 #  21    0x6037db  6      OPC=movl_r32_imm32   
  leaq 0x601080(,%rcx,4), %rbx         #  22    0x6037e1  8      OPC=leaq_r64_m16     
  movl $0x601080, %r14d                #  23    0x6037e9  6      OPC=movl_r32_imm32   
  cmpq %r9, %rsi                       #  24    0x6037ef  3      OPC=cmpq_r64_r64     
  setae %r9b                           #  25    0x6037f2  4      OPC=setae_r8         
  cmpq %r11, %r10                      #  26    0x6037f6  3      OPC=cmpq_r64_r64     
  setbe %r11b                          #  27    0x6037f9  4      OPC=setbe_r8         
  cmpq %r14, %rsi                      #  28    0x6037fd  3      OPC=cmpq_r64_r64     
  setae %cl                            #  29    0x603800  3      OPC=setae_r8         
  cmpq %rbx, %r10                      #  30    0x603803  3      OPC=cmpq_r64_r64     
  setbe %bl                            #  31    0x603806  3      OPC=setbe_r8         
  xorl %esi, %esi                      #  32    0x603809  2      OPC=xorl_r32_r32     
  testb %bl, %cl                       #  33    0x60380b  2      OPC=testb_r8_r8      
  jne .L_603847                        #  34    0x60380d  2      OPC=jne_label        
  andb %r9b, %r11b                     #  35    0x60380f  3      OPC=andb_r8_r8       
  jne .L_603847                        #  36    0x603812  2      OPC=jne_label        
  xorl %ecx, %ecx                      #  37    0x603814  2      OPC=xorl_r32_r32     
  leaq (,%r8,4), %rsi                  #  38    0x603816  8      OPC=leaq_r64_m16     
  xchgw %ax, %ax                       #  39    0x60381e  2      OPC=xchgw_r16_ax     
.L_603820:                             #        0x603820  0      OPC=<label>          
  movdqa 0x601280(,%rcx,4), %xmm0      #  40    0x603820  9      OPC=movdqa_xmm_m128  
  paddd 0x601080(,%rcx,4), %xmm0       #  41    0x603829  9      OPC=paddd_xmm_m128   
  movdqa %xmm0, 0x601080(%rsi,%rcx,4)  #  42    0x603832  9      OPC=movdqa_m128_xmm  
  addq $0x4, %rcx                      #  43    0x60383b  4      OPC=addq_r64_imm8    
  cmpq %rcx, %rdi                      #  44    0x60383f  3      OPC=cmpq_r64_r64     
  jne .L_603820                        #  45    0x603842  2      OPC=jne_label        
  movq %rdi, %rsi                      #  46    0x603844  3      OPC=movq_r64_r64     
.L_603847:                             #        0x603847  0      OPC=<label>          
  cmpq %rsi, %rdx                      #  47    0x603847  3      OPC=cmpq_r64_r64     
  je .L_60387b                         #  48    0x60384a  2      OPC=je_label         
  addq %rsi, %r8                       #  49    0x60384c  3      OPC=addq_r64_r64     
  leaq 0x601080(,%r8,4), %rcx          #  50    0x60384f  8      OPC=leaq_r64_m16     
  nop                                  #  51    0x603857  1      OPC=nop              
  nop                                  #  52    0x603858  1      OPC=nop              
  nop                                  #  53    0x603859  1      OPC=nop              
  nop                                  #  54    0x60385a  1      OPC=nop              
  nop                                  #  55    0x60385b  1      OPC=nop              
  nop                                  #  56    0x60385c  1      OPC=nop              
  nop                                  #  57    0x60385d  1      OPC=nop              
  nop                                  #  58    0x60385e  1      OPC=nop              
  nop                                  #  59    0x60385f  1      OPC=nop              
.L_603860:                             #        0x603860  0      OPC=<label>          
  movl 0x601280(,%rsi,4), %edx         #  60    0x603860  7      OPC=movl_r32_m32     
  addl 0x601080(,%rsi,4), %edx         #  61    0x603867  7      OPC=addl_r32_m32     
  movl %edx, (%rcx)                    #  62    0x60386e  2      OPC=movl_m32_r32     
  incq %rsi                            #  63    0x603870  3      OPC=incq_r64         
  addq $0x4, %rcx                      #  64    0x603873  4      OPC=addq_r64_imm8    
  cmpl %eax, %esi                      #  65    0x603877  2      OPC=cmpl_r32_r32     
  jl .L_603860                         #  66    0x603879  2      OPC=jl_label         
.L_60387b:                             #        0x60387b  0      OPC=<label>          
  xorl %eax, %eax                      #  67    0x60387b  2      OPC=xorl_r32_r32     
  popq %rbx                            #  68    0x60387d  1      OPC=popq_r64_1       
  popq %r14                            #  69    0x60387e  2      OPC=popq_r64_1       
  retq                                 #  70    0x603880  1      OPC=retq             
  nop                                  #  71    0x603881  1      OPC=nop              
  nop                                  #  72    0x603882  1      OPC=nop              
  nop                                  #  73    0x603883  1      OPC=nop              
  nop                                  #  74    0x603884  1      OPC=nop              
  nop                                  #  75    0x603885  1      OPC=nop              
  nop                                  #  76    0x603886  1      OPC=nop              
  nop                                  #  77    0x603887  1      OPC=nop              
  nop                                  #  78    0x603888  1      OPC=nop              
  nop                                  #  79    0x603889  1      OPC=nop              
  nop                                  #  80    0x60388a  1      OPC=nop              
  nop                                  #  81    0x60388b  1      OPC=nop              
  nop                                  #  82    0x60388c  1      OPC=nop              
  nop                                  #  83    0x60388d  1      OPC=nop              
  nop                                  #  84    0x60388e  1      OPC=nop              
  nop                                  #  85    0x60388f  1      OPC=nop              
                                                                                      
.size s173, .-s173

