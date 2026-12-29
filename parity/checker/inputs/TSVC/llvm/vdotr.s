  .text
  .globl vdotr
  .type vdotr, @function

#! file-offset 0x4570
#! rip-offset  0x604570
#! capacity    192 bytes

# Text                             #  Line  RIP       Bytes  Opcode               
.vdotr:                            #        0x604570  0      OPC=<label>          
  xorl %eax, %eax                  #  1     0x604570  2      OPC=xorl_r32_r32     
  testl %edi, %edi                 #  2     0x604572  2      OPC=testl_r32_r32    
  jle .L_604628                    #  3     0x604574  6      OPC=jle_label_1      
  leal (,%rdi,8), %ecx             #  4     0x60457a  7      OPC=leal_r32_m16     
  leal -0x1(,%rdi,8), %eax         #  5     0x604581  7      OPC=leal_r32_m16     
  incq %rax                        #  6     0x604588  3      OPC=incq_r64         
  cmpl $0x1, %ecx                  #  7     0x60458b  3      OPC=cmpl_r32_imm8    
  movl $0x1, %esi                  #  8     0x60458e  5      OPC=movl_r32_imm32   
  cmovgq %rax, %rsi                #  9     0x604593  4      OPC=cmovgq_r64_r64   
  xorl %edx, %edx                  #  10    0x604597  2      OPC=xorl_r32_r32     
  movq %rsi, %rax                  #  11    0x604599  3      OPC=movq_r64_r64     
  andq $0xfffffff8, %rax           #  12    0x60459c  4      OPC=andq_r64_imm8    
  pxor %xmm0, %xmm0                #  13    0x6045a0  4      OPC=pxor_xmm_xmm     
  pxor %xmm1, %xmm1                #  14    0x6045a4  4      OPC=pxor_xmm_xmm     
  je .L_6045f2                     #  15    0x6045a8  2      OPC=je_label         
  nop                              #  16    0x6045aa  1      OPC=nop              
  nop                              #  17    0x6045ab  1      OPC=nop              
  nop                              #  18    0x6045ac  1      OPC=nop              
  nop                              #  19    0x6045ad  1      OPC=nop              
  nop                              #  20    0x6045ae  1      OPC=nop              
  nop                              #  21    0x6045af  1      OPC=nop              
.L_6045b0:                         #        0x6045b0  0      OPC=<label>          
  movdqa %xmm1, %xmm2              #  22    0x6045b0  4      OPC=movdqa_xmm_xmm   
  movdqa %xmm0, %xmm3              #  23    0x6045b4  4      OPC=movdqa_xmm_xmm   
  movdqa 0x601280(,%rdx,4), %xmm0  #  24    0x6045b8  9      OPC=movdqa_xmm_m128  
  movdqa 0x601290(,%rdx,4), %xmm1  #  25    0x6045c1  9      OPC=movdqa_xmm_m128  
  pmulld 0x601080(,%rdx,4), %xmm0  #  26    0x6045ca  10     OPC=pmulld_xmm_m128  
  pmulld 0x601090(,%rdx,4), %xmm1  #  27    0x6045d4  10     OPC=pmulld_xmm_m128  
  paddd %xmm3, %xmm0               #  28    0x6045de  4      OPC=paddd_xmm_xmm    
  paddd %xmm2, %xmm1               #  29    0x6045e2  4      OPC=paddd_xmm_xmm    
  addq $0x8, %rdx                  #  30    0x6045e6  4      OPC=addq_r64_imm8    
  cmpq %rdx, %rax                  #  31    0x6045ea  3      OPC=cmpq_r64_r64     
  jne .L_6045b0                    #  32    0x6045ed  2      OPC=jne_label        
  movq %rax, %rdx                  #  33    0x6045ef  3      OPC=movq_r64_r64     
.L_6045f2:                         #        0x6045f2  0      OPC=<label>          
  paddd %xmm1, %xmm0               #  34    0x6045f2  4      OPC=paddd_xmm_xmm    
  movdqa %xmm0, %xmm1              #  35    0x6045f6  4      OPC=movdqa_xmm_xmm   
  movhlps %xmm1, %xmm1             #  36    0x6045fa  3      OPC=movhlps_xmm_xmm  
  paddd %xmm0, %xmm1               #  37    0x6045fd  4      OPC=paddd_xmm_xmm    
  phaddd %xmm1, %xmm1              #  38    0x604601  5      OPC=phaddd_xmm_xmm   
  movd %xmm1, %eax                 #  39    0x604606  4      OPC=movd_r32_xmm     
  cmpq %rdx, %rsi                  #  40    0x60460a  3      OPC=cmpq_r64_r64     
  je .L_604628                     #  41    0x60460d  2      OPC=je_label         
  nop                              #  42    0x60460f  1      OPC=nop              
.L_604610:                         #        0x604610  0      OPC=<label>          
  movl 0x601280(,%rdx,4), %esi     #  43    0x604610  7      OPC=movl_r32_m32     
  imull 0x601080(,%rdx,4), %esi    #  44    0x604617  8      OPC=imull_r32_m32    
  addl %esi, %eax                  #  45    0x60461f  2      OPC=addl_r32_r32     
  incq %rdx                        #  46    0x604621  3      OPC=incq_r64         
  cmpl %ecx, %edx                  #  47    0x604624  2      OPC=cmpl_r32_r32     
  jl .L_604610                     #  48    0x604626  2      OPC=jl_label         
.L_604628:                         #        0x604628  0      OPC=<label>          
  retq                             #  49    0x604628  1      OPC=retq             
  nop                              #  50    0x604629  1      OPC=nop              
  nop                              #  51    0x60462a  1      OPC=nop              
  nop                              #  52    0x60462b  1      OPC=nop              
  nop                              #  53    0x60462c  1      OPC=nop              
  nop                              #  54    0x60462d  1      OPC=nop              
  nop                              #  55    0x60462e  1      OPC=nop              
  nop                              #  56    0x60462f  1      OPC=nop              
                                                                                  
.size vdotr, .-vdotr

