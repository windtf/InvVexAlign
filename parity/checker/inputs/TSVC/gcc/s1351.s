  .text
  .globl s1351
  .type s1351, @function

#! file-offset 0x4540
#! rip-offset  0x604540
#! capacity    64 bytes

# Text                          #  Line  RIP       Bytes  Opcode               
.s1351:                         #        0x604540  0      OPC=<label>          
  shll $0x3, %edi               #  1     0x604540  3      OPC=shll_r32_imm8    
  testl %edi, %edi              #  2     0x604543  2      OPC=testl_r32_r32    
  jle .L_604576                 #  3     0x604545  2      OPC=jle_label        
  subl $0x4, %edi               #  4     0x604547  3      OPC=subl_r32_imm8    
  xorl %eax, %eax               #  5     0x60454a  2      OPC=xorl_r32_r32     
  xorl %edx, %edx               #  6     0x60454c  2      OPC=xorl_r32_r32     
  shrl $0x2, %edi               #  7     0x60454e  3      OPC=shrl_r32_imm8    
  addl $0x1, %edi               #  8     0x604551  3      OPC=addl_r32_imm8    
.L_604554:                      #        0x604554  0      OPC=<label>          
  movdqa 0x601280(%rax), %xmm0  #  9     0x604554  8      OPC=movdqa_xmm_m128  
  addl $0x1, %edx               #  10    0x60455c  3      OPC=addl_r32_imm8    
  addq $0x10, %rax              #  11    0x60455f  4      OPC=addq_r64_imm8    
  paddd 0x601470(%rax), %xmm0   #  12    0x604563  8      OPC=paddd_xmm_m128   
  movaps %xmm0, 0x601070(%rax)  #  13    0x60456b  7      OPC=movaps_m128_xmm  
  cmpl %edx, %edi               #  14    0x604572  2      OPC=cmpl_r32_r32     
  ja .L_604554                  #  15    0x604574  2      OPC=ja_label         
.L_604576:                      #        0x604576  0      OPC=<label>          
  xorl %eax, %eax               #  16    0x604576  2      OPC=xorl_r32_r32     
  retq                          #  17    0x604578  1      OPC=retq             
  nop                           #  18    0x604579  1      OPC=nop              
  nop                           #  19    0x60457a  1      OPC=nop              
  nop                           #  20    0x60457b  1      OPC=nop              
  nop                           #  21    0x60457c  1      OPC=nop              
  nop                           #  22    0x60457d  1      OPC=nop              
  nop                           #  23    0x60457e  1      OPC=nop              
  nop                           #  24    0x60457f  1      OPC=nop              
                                                                               
.size s1351, .-s1351

