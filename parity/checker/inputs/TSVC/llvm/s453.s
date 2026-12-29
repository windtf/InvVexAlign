  .text
  .globl s453
  .type s453, @function

#! file-offset 0x47d0
#! rip-offset  0x6047d0
#! capacity    48 bytes

# Text                          #  Line  RIP       Bytes  Opcode              
.s453:                          #        0x6047d0  0      OPC=<label>         
  xorl %eax, %eax               #  1     0x6047d0  2      OPC=xorl_r32_r32    
  testl %edi, %edi              #  2     0x6047d2  2      OPC=testl_r32_r32   
  jle .L_6047fb                 #  3     0x6047d4  2      OPC=jle_label       
  shll $0x3, %edi               #  4     0x6047d6  3      OPC=shll_r32_imm8   
  movl $0x2, %ecx               #  5     0x6047d9  5      OPC=movl_r32_imm32  
  xchgw %ax, %ax                #  6     0x6047de  2      OPC=xchgw_r16_ax    
.L_6047e0:                      #        0x6047e0  0      OPC=<label>         
  movl 0x601280(,%rax,4), %edx  #  7     0x6047e0  7      OPC=movl_r32_m32    
  imull %ecx, %edx              #  8     0x6047e7  3      OPC=imull_r32_r32   
  movl %edx, 0x601080(,%rax,4)  #  9     0x6047ea  7      OPC=movl_m32_r32    
  incq %rax                     #  10    0x6047f1  3      OPC=incq_r64        
  addl $0x2, %ecx               #  11    0x6047f4  3      OPC=addl_r32_imm8   
  cmpl %edi, %eax               #  12    0x6047f7  2      OPC=cmpl_r32_r32    
  jl .L_6047e0                  #  13    0x6047f9  2      OPC=jl_label        
.L_6047fb:                      #        0x6047fb  0      OPC=<label>         
  xorl %eax, %eax               #  14    0x6047fb  2      OPC=xorl_r32_r32    
  retq                          #  15    0x6047fd  1      OPC=retq            
  xchgw %ax, %ax                #  16    0x6047fe  2      OPC=xchgw_r16_ax    
                                                                              
.size s453, .-s453

