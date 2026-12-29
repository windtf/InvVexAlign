  .text
  .globl vpvts
  .type vpvts, @function

#! file-offset 0x4720
#! rip-offset  0x604720
#! capacity    96 bytes

# Text                          #  Line  RIP       Bytes  Opcode                   
.vpvts:                         #        0x604720  0      OPC=<label>              
  leal (,%rdi,8), %eax          #  1     0x604720  7      OPC=leal_r32_m16         
  testl %eax, %eax              #  2     0x604727  2      OPC=testl_r32_r32        
  jle .L_604777                 #  3     0x604729  2      OPC=jle_label            
  movl %esi, -0xc(%rsp)         #  4     0x60472b  4      OPC=movl_m32_r32         
  subl $0x4, %eax               #  5     0x60472f  3      OPC=subl_r32_imm8        
  xorl %edx, %edx               #  6     0x604732  2      OPC=xorl_r32_r32         
  movd -0xc(%rsp), %xmm2        #  7     0x604734  6      OPC=movd_xmm_m32         
  shrl $0x2, %eax               #  8     0x60473a  3      OPC=shrl_r32_imm8        
  leal 0x1(%rax), %ecx          #  9     0x60473d  3      OPC=leal_r32_m16         
  xorl %eax, %eax               #  10    0x604740  2      OPC=xorl_r32_r32         
  pshufd $0x0, %xmm2, %xmm1     #  11    0x604742  5      OPC=pshufd_xmm_xmm_imm8  
  nop                           #  12    0x604747  1      OPC=nop                  
  nop                           #  13    0x604748  1      OPC=nop                  
  nop                           #  14    0x604749  1      OPC=nop                  
  nop                           #  15    0x60474a  1      OPC=nop                  
  nop                           #  16    0x60474b  1      OPC=nop                  
  nop                           #  17    0x60474c  1      OPC=nop                  
  nop                           #  18    0x60474d  1      OPC=nop                  
  nop                           #  19    0x60474e  1      OPC=nop                  
  nop                           #  20    0x60474f  1      OPC=nop                  
.L_604750:                      #        0x604750  0      OPC=<label>              
  movdqa 0x601280(%rax), %xmm0  #  21    0x604750  8      OPC=movdqa_xmm_m128      
  addl $0x1, %edx               #  22    0x604758  3      OPC=addl_r32_imm8        
  addq $0x10, %rax              #  23    0x60475b  4      OPC=addq_r64_imm8        
  pmulld %xmm1, %xmm0           #  24    0x60475f  5      OPC=pmulld_xmm_xmm       
  paddd 0x601070(%rax), %xmm0   #  25    0x604764  8      OPC=paddd_xmm_m128       
  movaps %xmm0, 0x601070(%rax)  #  26    0x60476c  7      OPC=movaps_m128_xmm      
  cmpl %edx, %ecx               #  27    0x604773  2      OPC=cmpl_r32_r32         
  ja .L_604750                  #  28    0x604775  2      OPC=ja_label             
.L_604777:                      #        0x604777  0      OPC=<label>              
  xorl %eax, %eax               #  29    0x604777  2      OPC=xorl_r32_r32         
  retq                          #  30    0x604779  1      OPC=retq                 
  nop                           #  31    0x60477a  1      OPC=nop                  
  nop                           #  32    0x60477b  1      OPC=nop                  
  nop                           #  33    0x60477c  1      OPC=nop                  
  nop                           #  34    0x60477d  1      OPC=nop                  
  nop                           #  35    0x60477e  1      OPC=nop                  
  nop                           #  36    0x60477f  1      OPC=nop                  
                                                                                   
.size vpvts, .-vpvts

