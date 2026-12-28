  .text
  .globl s452
  .type s452, @function

#! file-offset 0x376a
#! rip-offset  0x60376a
#! capacity    94 bytes

# Text                                #  Line  RIP       Bytes  Opcode                 
.s452:                                #        0x60376a  0      OPC=<label>            
  leal (,%rdi,8), %eax                #  1     0x60376a  7      OPC=leal_r32_m16       
  testl %eax, %eax                    #  2     0x603771  2      OPC=testl_r32_r32      
  jle .L_6037c2                       #  3     0x603773  2      OPC=jle_label          
  subl $0x1, %eax                     #  4     0x603775  3      OPC=subl_r32_imm8      
  leaq 0x1(%rax), %rcx                #  5     0x603778  4      OPC=leaq_r64_m16       
  movl $0x0, %edx                     #  6     0x60377c  5      OPC=movl_r32_imm32     
.L_603781:                            #        0x603781  0      OPC=<label>            
  pxor %xmm2, %xmm2                   #  7     0x603781  4      OPC=pxor_xmm_xmm       
  cvtsi2ssl 0x601280(,%rdx,4), %xmm2  #  8     0x603785  9      OPC=cvtsi2ssl_xmm_m32  
  pxor %xmm0, %xmm0                   #  9     0x60378e  4      OPC=pxor_xmm_xmm       
  cvtsi2ssl 0x601480(,%rdx,4), %xmm0  #  10    0x603792  9      OPC=cvtsi2ssl_xmm_m32  
  leal 0x1(%rdx), %eax                #  11    0x60379b  3      OPC=leal_r32_m16       
  pxor %xmm1, %xmm1                   #  12    0x60379e  4      OPC=pxor_xmm_xmm       
  cvtsi2ssl %eax, %xmm1               #  13    0x6037a2  4      OPC=cvtsi2ssl_xmm_r32  
  mulss %xmm1, %xmm0                  #  14    0x6037a6  4      OPC=mulss_xmm_xmm      
  addss %xmm2, %xmm0                  #  15    0x6037aa  4      OPC=addss_xmm_xmm      
  cvttss2si %xmm0, %eax               #  16    0x6037ae  4      OPC=cvttss2si_r32_xmm  
  movl %eax, 0x601080(,%rdx,4)        #  17    0x6037b2  7      OPC=movl_m32_r32       
  addq $0x1, %rdx                     #  18    0x6037b9  4      OPC=addq_r64_imm8      
  cmpq %rcx, %rdx                     #  19    0x6037bd  3      OPC=cmpq_r64_r64       
  jne .L_603781                       #  20    0x6037c0  2      OPC=jne_label          
.L_6037c2:                            #        0x6037c2  0      OPC=<label>            
  movl $0x0, %eax                     #  21    0x6037c2  5      OPC=movl_r32_imm32     
  retq                                #  22    0x6037c7  1      OPC=retq               
                                                                                       
.size s452, .-s452

