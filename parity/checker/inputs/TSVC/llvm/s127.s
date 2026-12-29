  .text
  .globl s127
  .type s127, @function

#! file-offset 0x3640
#! rip-offset  0x603640
#! capacity    96 bytes

# Text                           #  Line  RIP       Bytes  Opcode             
.s127:                           #        0x603640  0      OPC=<label>        
  leal -0x1(,%rdi,4), %eax       #  1     0x603640  7      OPC=leal_r32_m16   
  testl %eax, %eax               #  2     0x603647  2      OPC=testl_r32_r32  
  jle .L_603699                  #  3     0x603649  2      OPC=jle_label      
  leal -0x1(,%rdi,4), %eax       #  4     0x60364b  7      OPC=leal_r32_m16   
  xorl %ecx, %ecx                #  5     0x603652  2      OPC=xorl_r32_r32   
  nop                            #  6     0x603654  1      OPC=nop            
  nop                            #  7     0x603655  1      OPC=nop            
  nop                            #  8     0x603656  1      OPC=nop            
  nop                            #  9     0x603657  1      OPC=nop            
  nop                            #  10    0x603658  1      OPC=nop            
  nop                            #  11    0x603659  1      OPC=nop            
  nop                            #  12    0x60365a  1      OPC=nop            
  nop                            #  13    0x60365b  1      OPC=nop            
  nop                            #  14    0x60365c  1      OPC=nop            
  nop                            #  15    0x60365d  1      OPC=nop            
  nop                            #  16    0x60365e  1      OPC=nop            
  nop                            #  17    0x60365f  1      OPC=nop            
.L_603660:                       #        0x603660  0      OPC=<label>        
  movl 0x601280(,%rcx,4), %edx   #  18    0x603660  7      OPC=movl_r32_m32   
  movl 0x601680(,%rcx,4), %esi   #  19    0x603667  7      OPC=movl_r32_m32   
  movl 0x601480(,%rcx,4), %edi   #  20    0x60366e  7      OPC=movl_r32_m32   
  imull %esi, %edi               #  21    0x603675  3      OPC=imull_r32_r32  
  addl %edx, %edi                #  22    0x603678  2      OPC=addl_r32_r32   
  movl %edi, 0x601080(,%rcx,8)   #  23    0x60367a  7      OPC=movl_m32_r32   
  imull 0x601880(,%rcx,4), %esi  #  24    0x603681  8      OPC=imull_r32_m32  
  addl %edx, %esi                #  25    0x603689  2      OPC=addl_r32_r32   
  movl %esi, 0x601084(,%rcx,8)   #  26    0x60368b  7      OPC=movl_m32_r32   
  incq %rcx                      #  27    0x603692  3      OPC=incq_r64       
  cmpl %ecx, %eax                #  28    0x603695  2      OPC=cmpl_r32_r32   
  jne .L_603660                  #  29    0x603697  2      OPC=jne_label      
.L_603699:                       #        0x603699  0      OPC=<label>        
  xorl %eax, %eax                #  30    0x603699  2      OPC=xorl_r32_r32   
  retq                           #  31    0x60369b  1      OPC=retq           
  nop                            #  32    0x60369c  1      OPC=nop            
  nop                            #  33    0x60369d  1      OPC=nop            
  nop                            #  34    0x60369e  1      OPC=nop            
  nop                            #  35    0x60369f  1      OPC=nop            
                                                                              
.size s127, .-s127

