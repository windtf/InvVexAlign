  .text
  .globl func_2
  .type func_2, @function

#! file-offset 0x6a6
#! rip-offset  0x4006a6
#! capacity    26 bytes

# Text               #  Line  RIP       Bytes  Opcode             
.func_2:             #        0x4006a6  0      OPC=<label>        
  cmpb $0x0, (%rdi)  #  1     0x4006a6  3      OPC=cmpb_m8_imm8   
  je .L_4006b9       #  2     0x4006a9  2      OPC=je_label       
  movq %rdi, %rax    #  3     0x4006ab  3      OPC=movq_r64_r64   
.L_4006ae:           #        0x4006ae  0      OPC=<label>        
  addq $0x1, %rax    #  4     0x4006ae  4      OPC=addq_r64_imm8  
  cmpb $0x0, (%rax)  #  5     0x4006b2  3      OPC=cmpb_m8_imm8   
  jne .L_4006ae      #  6     0x4006b5  2      OPC=jne_label      
  jmpq .L_4006bc     #  7     0x4006b7  2      OPC=jmpq_label     
.L_4006b9:           #        0x4006b9  0      OPC=<label>        
  movq %rdi, %rax    #  8     0x4006b9  3      OPC=movq_r64_r64   
.L_4006bc:           #        0x4006bc  0      OPC=<label>        
  subq %rdi, %rax    #  9     0x4006bc  3      OPC=subq_r64_r64   
  retq               #  10    0x4006bf  1      OPC=retq           
                                                                  
.size func_2, .-func_2

