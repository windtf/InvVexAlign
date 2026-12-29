  .text
  .globl s176
  .type s176, @function

#! file-offset 0x48a0
#! rip-offset  0x6048a0
#! capacity    80 bytes

# Text                          #  Line  RIP       Bytes  Opcode              
.s176:                          #        0x6048a0  0      OPC=<label>         
  testl %edi, %edi              #  1     0x6048a0  2      OPC=testl_r32_r32   
  movl %edi, %r9d               #  2     0x6048a2  3      OPC=movl_r32_r32    
  jle .L_6048e8                 #  3     0x6048a5  2      OPC=jle_label       
  decl %edi                     #  4     0x6048a7  2      OPC=decl_r32        
  xorl %r8d, %r8d               #  5     0x6048a9  3      OPC=xorl_r32_r32    
  nop                           #  6     0x6048ac  1      OPC=nop             
  nop                           #  7     0x6048ad  1      OPC=nop             
  nop                           #  8     0x6048ae  1      OPC=nop             
  nop                           #  9     0x6048af  1      OPC=nop             
.L_6048b0:                      #        0x6048b0  0      OPC=<label>         
  movl 0x601480(,%r8,4), %edx   #  10    0x6048b0  8      OPC=movl_r32_m32    
  movl %edi, %esi               #  11    0x6048b8  2      OPC=movl_r32_r32    
  xorl %ecx, %ecx               #  12    0x6048ba  2      OPC=xorl_r32_r32    
  nop                           #  13    0x6048bc  1      OPC=nop             
  nop                           #  14    0x6048bd  1      OPC=nop             
  nop                           #  15    0x6048be  1      OPC=nop             
  nop                           #  16    0x6048bf  1      OPC=nop             
.L_6048c0:                      #        0x6048c0  0      OPC=<label>         
  movslq %esi, %rsi             #  17    0x6048c0  3      OPC=movslq_r64_r32  
  movl 0x601280(,%rsi,4), %eax  #  18    0x6048c3  7      OPC=movl_r32_m32    
  imull %edx, %eax              #  19    0x6048ca  3      OPC=imull_r32_r32   
  addl %eax, 0x601080(,%rcx,4)  #  20    0x6048cd  7      OPC=addl_m32_r32    
  incq %rcx                     #  21    0x6048d4  3      OPC=incq_r64        
  incl %esi                     #  22    0x6048d7  2      OPC=incl_r32        
  cmpl %ecx, %r9d               #  23    0x6048d9  3      OPC=cmpl_r32_r32    
  jne .L_6048c0                 #  24    0x6048dc  2      OPC=jne_label       
  incq %r8                      #  25    0x6048de  3      OPC=incq_r64        
  decl %edi                     #  26    0x6048e1  2      OPC=decl_r32        
  cmpl %r9d, %r8d               #  27    0x6048e3  3      OPC=cmpl_r32_r32    
  jne .L_6048b0                 #  28    0x6048e6  2      OPC=jne_label       
.L_6048e8:                      #        0x6048e8  0      OPC=<label>         
  xorl %eax, %eax               #  29    0x6048e8  2      OPC=xorl_r32_r32    
  retq                          #  30    0x6048ea  1      OPC=retq            
  nop                           #  31    0x6048eb  1      OPC=nop             
  nop                           #  32    0x6048ec  1      OPC=nop             
  nop                           #  33    0x6048ed  1      OPC=nop             
  nop                           #  34    0x6048ee  1      OPC=nop             
  nop                           #  35    0x6048ef  1      OPC=nop             
                                                                              
.size s176, .-s176

