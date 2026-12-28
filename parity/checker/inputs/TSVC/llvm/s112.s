  .text
  .globl s112
  .type s112, @function

#! file-offset 0x31f0
#! rip-offset  0x6031f0
#! capacity    80 bytes

# Text                          #  Line  RIP       Bytes  Opcode              
.s112:                          #        0x6031f0  0      OPC=<label>         
  leal -0x1(,%rdi,8), %eax      #  1     0x6031f0  7      OPC=leal_r32_m16    
  testl %eax, %eax              #  2     0x6031f7  2      OPC=testl_r32_r32   
  jle .L_60323c                 #  3     0x6031f9  2      OPC=jle_label       
  leal -0x2(,%rdi,8), %ecx      #  4     0x6031fb  7      OPC=leal_r32_m16    
  movslq %ecx, %rcx             #  5     0x603202  3      OPC=movslq_r64_r32  
  leaq 0x601080(,%rcx,4), %rcx  #  6     0x603205  8      OPC=leaq_r64_m16    
  leal -0x1(,%rdi,8), %edx      #  7     0x60320d  7      OPC=leal_r32_m16    
  movslq %edx, %rdx             #  8     0x603214  3      OPC=movslq_r64_r32  
  shlq $0x2, %rdx               #  9     0x603217  4      OPC=shlq_r64_imm8   
  nop                           #  10    0x60321b  1      OPC=nop             
  nop                           #  11    0x60321c  1      OPC=nop             
  nop                           #  12    0x60321d  1      OPC=nop             
  nop                           #  13    0x60321e  1      OPC=nop             
  nop                           #  14    0x60321f  1      OPC=nop             
.L_603220:                      #        0x603220  0      OPC=<label>         
  movl 0x601280(%rdx), %esi     #  15    0x603220  6      OPC=movl_r32_m32    
  addl (%rcx), %esi             #  16    0x603226  2      OPC=addl_r32_m32    
  movl %esi, 0x601080(%rdx)     #  17    0x603228  6      OPC=movl_m32_r32    
  decl %eax                     #  18    0x60322e  2      OPC=decl_r32        
  addq $0xfffffffc, %rcx        #  19    0x603230  4      OPC=addq_r64_imm8   
  addq $0xfffffffc, %rdx        #  20    0x603234  4      OPC=addq_r64_imm8   
  testl %eax, %eax              #  21    0x603238  2      OPC=testl_r32_r32   
  jg .L_603220                  #  22    0x60323a  2      OPC=jg_label        
.L_60323c:                      #        0x60323c  0      OPC=<label>         
  xorl %eax, %eax               #  23    0x60323c  2      OPC=xorl_r32_r32    
  retq                          #  24    0x60323e  1      OPC=retq            
  nop                           #  25    0x60323f  1      OPC=nop             
                                                                              
.size s112, .-s112

