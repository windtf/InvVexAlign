  .text
  .globl vtvtv
  .type vtvtv, @function

#! file-offset 0x44a0
#! rip-offset  0x6044a0
#! capacity    208 bytes

# Text                             #  Line  RIP       Bytes  Opcode               
.vtvtv:                            #        0x6044a0  0      OPC=<label>          
  testl %edi, %edi                 #  1     0x6044a0  2      OPC=testl_r32_r32    
  jle .L_604565                    #  2     0x6044a2  6      OPC=jle_label_1      
  leal (,%rdi,8), %eax             #  3     0x6044a8  7      OPC=leal_r32_m16     
  leal -0x1(,%rdi,8), %ecx         #  4     0x6044af  7      OPC=leal_r32_m16     
  incq %rcx                        #  5     0x6044b6  3      OPC=incq_r64         
  cmpl $0x1, %eax                  #  6     0x6044b9  3      OPC=cmpl_r32_imm8    
  movl $0x1, %edx                  #  7     0x6044bc  5      OPC=movl_r32_imm32   
  cmovgq %rcx, %rdx                #  8     0x6044c1  4      OPC=cmovgq_r64_r64   
  xorl %ecx, %ecx                  #  9     0x6044c5  2      OPC=xorl_r32_r32     
  movq %rdx, %rsi                  #  10    0x6044c7  3      OPC=movq_r64_r64     
  andq $0xfffffff8, %rsi           #  11    0x6044ca  4      OPC=andq_r64_imm8    
  je .L_60452c                     #  12    0x6044ce  2      OPC=je_label         
.L_6044d0:                         #        0x6044d0  0      OPC=<label>          
  movdqa 0x601480(,%rcx,4), %xmm0  #  13    0x6044d0  9      OPC=movdqa_xmm_m128  
  movdqa 0x601490(,%rcx,4), %xmm1  #  14    0x6044d9  9      OPC=movdqa_xmm_m128  
  pmulld 0x601280(,%rcx,4), %xmm0  #  15    0x6044e2  10     OPC=pmulld_xmm_m128  
  pmulld 0x601290(,%rcx,4), %xmm1  #  16    0x6044ec  10     OPC=pmulld_xmm_m128  
  movdqa 0x601090(,%rcx,4), %xmm2  #  17    0x6044f6  9      OPC=movdqa_xmm_m128  
  pmulld 0x601080(,%rcx,4), %xmm0  #  18    0x6044ff  10     OPC=pmulld_xmm_m128  
  pmulld %xmm1, %xmm2              #  19    0x604509  5      OPC=pmulld_xmm_xmm   
  movdqa %xmm0, 0x601080(,%rcx,4)  #  20    0x60450e  9      OPC=movdqa_m128_xmm  
  movdqa %xmm2, 0x601090(,%rcx,4)  #  21    0x604517  9      OPC=movdqa_m128_xmm  
  addq $0x8, %rcx                  #  22    0x604520  4      OPC=addq_r64_imm8    
  cmpq %rcx, %rsi                  #  23    0x604524  3      OPC=cmpq_r64_r64     
  jne .L_6044d0                    #  24    0x604527  2      OPC=jne_label        
  movq %rsi, %rcx                  #  25    0x604529  3      OPC=movq_r64_r64     
.L_60452c:                         #        0x60452c  0      OPC=<label>          
  cmpq %rcx, %rdx                  #  26    0x60452c  3      OPC=cmpq_r64_r64     
  je .L_604565                     #  27    0x60452f  2      OPC=je_label         
  nop                              #  28    0x604531  1      OPC=nop              
  nop                              #  29    0x604532  1      OPC=nop              
  nop                              #  30    0x604533  1      OPC=nop              
  nop                              #  31    0x604534  1      OPC=nop              
  nop                              #  32    0x604535  1      OPC=nop              
  nop                              #  33    0x604536  1      OPC=nop              
  nop                              #  34    0x604537  1      OPC=nop              
  nop                              #  35    0x604538  1      OPC=nop              
  nop                              #  36    0x604539  1      OPC=nop              
  nop                              #  37    0x60453a  1      OPC=nop              
  nop                              #  38    0x60453b  1      OPC=nop              
  nop                              #  39    0x60453c  1      OPC=nop              
  nop                              #  40    0x60453d  1      OPC=nop              
  nop                              #  41    0x60453e  1      OPC=nop              
  nop                              #  42    0x60453f  1      OPC=nop              
.L_604540:                         #        0x604540  0      OPC=<label>          
  movl 0x601480(,%rcx,4), %edx     #  43    0x604540  7      OPC=movl_r32_m32     
  imull 0x601280(,%rcx,4), %edx    #  44    0x604547  8      OPC=imull_r32_m32    
  imull 0x601080(,%rcx,4), %edx    #  45    0x60454f  8      OPC=imull_r32_m32    
  movl %edx, 0x601080(,%rcx,4)     #  46    0x604557  7      OPC=movl_m32_r32     
  incq %rcx                        #  47    0x60455e  3      OPC=incq_r64         
  cmpl %eax, %ecx                  #  48    0x604561  2      OPC=cmpl_r32_r32     
  jl .L_604540                     #  49    0x604563  2      OPC=jl_label         
.L_604565:                         #        0x604565  0      OPC=<label>          
  xorl %eax, %eax                  #  50    0x604565  2      OPC=xorl_r32_r32     
  retq                             #  51    0x604567  1      OPC=retq             
  nop                              #  52    0x604568  1      OPC=nop              
  nop                              #  53    0x604569  1      OPC=nop              
  nop                              #  54    0x60456a  1      OPC=nop              
  nop                              #  55    0x60456b  1      OPC=nop              
  nop                              #  56    0x60456c  1      OPC=nop              
  nop                              #  57    0x60456d  1      OPC=nop              
  nop                              #  58    0x60456e  1      OPC=nop              
  nop                              #  59    0x60456f  1      OPC=nop              
                                                                                  
.size vtvtv, .-vtvtv

