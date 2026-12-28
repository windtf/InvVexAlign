  .text
  .globl s176
  .type s176, @function

#! file-offset 0x4b40
#! rip-offset  0x604b40
#! capacity    335 bytes

# Text                           #  Line  RIP       Bytes  Opcode                   
.s176:                           #        0x604b40  0      OPC=<label>              
  testl %edi, %edi               #  1     0x604b40  2      OPC=testl_r32_r32        
  jle .L_604c8c                  #  2     0x604b42  6      OPC=jle_label_1          
  movslq %edi, %rax              #  3     0x604b48  3      OPC=movslq_r64_r32       
  pushq %r15                     #  4     0x604b4b  2      OPC=pushq_r64_1          
  pushq %r14                     #  5     0x604b4d  2      OPC=pushq_r64_1          
  leaq 0x60127c(,%rax,4), %r8    #  6     0x604b4f  8      OPC=leaq_r64_m16         
  leal -0x4(%rdi), %eax          #  7     0x604b57  3      OPC=leal_r32_m16         
  pushq %r13                     #  8     0x604b5a  2      OPC=pushq_r64_1          
  pushq %r12                     #  9     0x604b5c  2      OPC=pushq_r64_1          
  leal -0x1(%rdi), %r12d         #  10    0x604b5e  4      OPC=leal_r32_m16         
  pushq %rbp                     #  11    0x604b62  1      OPC=pushq_r64_1          
  shrl $0x2, %eax                #  12    0x604b63  3      OPC=shrl_r32_imm8        
  pushq %rbx                     #  13    0x604b66  1      OPC=pushq_r64_1          
  movl $0x0, %r9d                #  14    0x604b67  6      OPC=movl_r32_imm32       
  addl $0x1, %eax                #  15    0x604b6d  3      OPC=addl_r32_imm8        
  movq %r12, %rbp                #  16    0x604b70  3      OPC=movq_r64_r64         
  addq $0x1, %r12                #  17    0x604b73  4      OPC=addq_r64_imm8        
  leal (,%rax,4), %r15d          #  18    0x604b77  8      OPC=leal_r32_m16         
  cmpl $0x2, %ebp                #  19    0x604b7f  3      OPC=cmpl_r32_imm8        
  movl %eax, -0xc(%rsp)          #  20    0x604b82  4      OPC=movl_m32_r32         
  cmoval %r15d, %r9d             #  21    0x604b86  4      OPC=cmoval_r32_r32       
  xorl %edx, %edx                #  22    0x604b8a  2      OPC=xorl_r32_r32         
  leal (%r9,%rdi,1), %eax        #  23    0x604b8c  4      OPC=leal_r32_m16         
  leal 0x1(%r9), %r14d           #  24    0x604b90  4      OPC=leal_r32_m16         
  leal 0x2(%r9), %r13d           #  25    0x604b94  4      OPC=leal_r32_m16         
  movslq %r9d, %r9               #  26    0x604b98  3      OPC=movslq_r64_r32       
  movl %eax, -0x18(%rsp)         #  27    0x604b9b  4      OPC=movl_m32_r32         
  leal (%rdi,%r14,1), %eax       #  28    0x604b9f  4      OPC=leal_r32_m16         
  movslq %r14d, %rbx             #  29    0x604ba3  3      OPC=movslq_r64_r32       
  movslq %r13d, %r11             #  30    0x604ba6  3      OPC=movslq_r64_r32       
  movl %eax, -0x10(%rsp)         #  31    0x604ba9  4      OPC=movl_m32_r32         
  leal (%rdi,%r13,1), %eax       #  32    0x604bad  4      OPC=leal_r32_m16         
  movl %eax, -0x14(%rsp)         #  33    0x604bb1  4      OPC=movl_m32_r32         
  nop                            #  34    0x604bb5  1      OPC=nop                  
  nop                            #  35    0x604bb6  1      OPC=nop                  
  nop                            #  36    0x604bb7  1      OPC=nop                  
.L_604bb8:                       #        0x604bb8  0      OPC=<label>              
  cmpl $0x2, %ebp                #  37    0x604bb8  3      OPC=cmpl_r32_imm8        
  movl %edx, %esi                #  38    0x604bbb  2      OPC=movl_r32_r32         
  movl 0x601480(,%rdx,4), %eax   #  39    0x604bbd  7      OPC=movl_r32_m32         
  jbe .L_604c08                  #  40    0x604bc4  2      OPC=jbe_label            
  movl %eax, -0x1c(%rsp)         #  41    0x604bc6  4      OPC=movl_m32_r32         
  xorl %ecx, %ecx                #  42    0x604bca  2      OPC=xorl_r32_r32         
  xorl %r10d, %r10d              #  43    0x604bcc  3      OPC=xorl_r32_r32         
  movd -0x1c(%rsp), %xmm2        #  44    0x604bcf  6      OPC=movd_xmm_m32         
  pshufd $0x0, %xmm2, %xmm1      #  45    0x604bd5  5      OPC=pshufd_xmm_xmm_imm8  
.L_604bda:                       #        0x604bda  0      OPC=<label>              
  movdqu (%r8,%rcx,1), %xmm0     #  46    0x604bda  6      OPC=movdqu_xmm_m128      
  addl $0x1, %r10d               #  47    0x604be0  4      OPC=addl_r32_imm8        
  addq $0x10, %rcx               #  48    0x604be4  4      OPC=addq_r64_imm8        
  pmulld %xmm1, %xmm0            #  49    0x604be8  5      OPC=pmulld_xmm_xmm       
  paddd 0x601070(%rcx), %xmm0    #  50    0x604bed  8      OPC=paddd_xmm_m128       
  movaps %xmm0, 0x601070(%rcx)   #  51    0x604bf5  7      OPC=movaps_m128_xmm      
  cmpl -0xc(%rsp), %r10d         #  52    0x604bfc  5      OPC=cmpl_r32_m32         
  jb .L_604bda                   #  53    0x604c01  2      OPC=jb_label             
  cmpl %edi, %r15d               #  54    0x604c03  3      OPC=cmpl_r32_r32         
  je .L_604c6e                   #  55    0x604c06  2      OPC=je_label             
.L_604c08:                       #        0x604c08  0      OPC=<label>              
  movl -0x18(%rsp), %ecx         #  56    0x604c08  4      OPC=movl_r32_m32         
  subl %esi, %ecx                #  57    0x604c0c  2      OPC=subl_r32_r32         
  subl $0x1, %ecx                #  58    0x604c0e  3      OPC=subl_r32_imm8        
  movslq %ecx, %rcx              #  59    0x604c11  3      OPC=movslq_r64_r32       
  movl 0x601280(,%rcx,4), %r10d  #  60    0x604c14  8      OPC=movl_r32_m32         
  imull %eax, %r10d              #  61    0x604c1c  4      OPC=imull_r32_r32        
  addl %r10d, 0x601080(,%r9,4)   #  62    0x604c20  8      OPC=addl_m32_r32         
  cmpl %r14d, %edi               #  63    0x604c28  3      OPC=cmpl_r32_r32         
  jle .L_604c6e                  #  64    0x604c2b  2      OPC=jle_label            
  movl -0x10(%rsp), %ecx         #  65    0x604c2d  4      OPC=movl_r32_m32         
  subl %esi, %ecx                #  66    0x604c31  2      OPC=subl_r32_r32         
  subl $0x1, %ecx                #  67    0x604c33  3      OPC=subl_r32_imm8        
  movslq %ecx, %rcx              #  68    0x604c36  3      OPC=movslq_r64_r32       
  movl 0x601280(,%rcx,4), %r10d  #  69    0x604c39  8      OPC=movl_r32_m32         
  imull %eax, %r10d              #  70    0x604c41  4      OPC=imull_r32_r32        
  addl %r10d, 0x601080(,%rbx,4)  #  71    0x604c45  8      OPC=addl_m32_r32         
  cmpl %r13d, %edi               #  72    0x604c4d  3      OPC=cmpl_r32_r32         
  jle .L_604c6e                  #  73    0x604c50  2      OPC=jle_label            
  movl -0x14(%rsp), %ecx         #  74    0x604c52  4      OPC=movl_r32_m32         
  subl %esi, %ecx                #  75    0x604c56  2      OPC=subl_r32_r32         
  subl $0x1, %ecx                #  76    0x604c58  3      OPC=subl_r32_imm8        
  movslq %ecx, %rcx              #  77    0x604c5b  3      OPC=movslq_r64_r32       
  imull 0x601280(,%rcx,4), %eax  #  78    0x604c5e  8      OPC=imull_r32_m32        
  addl %eax, 0x601080(,%r11,4)   #  79    0x604c66  8      OPC=addl_m32_r32         
.L_604c6e:                       #        0x604c6e  0      OPC=<label>              
  addq $0x1, %rdx                #  80    0x604c6e  4      OPC=addq_r64_imm8        
  subq $0x4, %r8                 #  81    0x604c72  4      OPC=subq_r64_imm8        
  cmpq %r12, %rdx                #  82    0x604c76  3      OPC=cmpq_r64_r64         
  jne .L_604bb8                  #  83    0x604c79  6      OPC=jne_label_1          
  popq %rbx                      #  84    0x604c7f  1      OPC=popq_r64_1           
  xorl %eax, %eax                #  85    0x604c80  2      OPC=xorl_r32_r32         
  popq %rbp                      #  86    0x604c82  1      OPC=popq_r64_1           
  popq %r12                      #  87    0x604c83  2      OPC=popq_r64_1           
  popq %r13                      #  88    0x604c85  2      OPC=popq_r64_1           
  popq %r14                      #  89    0x604c87  2      OPC=popq_r64_1           
  popq %r15                      #  90    0x604c89  2      OPC=popq_r64_1           
  retq                           #  91    0x604c8b  1      OPC=retq                 
.L_604c8c:                       #        0x604c8c  0      OPC=<label>              
  xorl %eax, %eax                #  92    0x604c8c  2      OPC=xorl_r32_r32         
  retq                           #  93    0x604c8e  1      OPC=retq                 
                                                                                    
.size s176, .-s176

