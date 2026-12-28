  .text
  .globl func_1
  .type func_1, @function

#! file-offset 0x6c0
#! rip-offset  0x4006c0
#! capacity    199 bytes

# Text                           #  Line  RIP       Bytes  Opcode              
.func_1:                         #        0x4006c0  0      OPC=<label>         
  testb $0x7, %dil               #  1     0x4006c0  4      OPC=testb_r8_imm8   
  je .L_4006e8                   #  2     0x4006c4  2      OPC=je_label        
  cmpb $0x0, (%rdi)              #  3     0x4006c6  3      OPC=cmpb_m8_imm8    
  je .L_4006d7                   #  4     0x4006c9  2      OPC=je_label        
  movq %rdi, %rax                #  5     0x4006cb  3      OPC=movq_r64_r64    
  jmpq .L_4006de                 #  6     0x4006ce  2      OPC=jmpq_label      
.L_4006d0:                       #        0x4006d0  0      OPC=<label>         
  cmpb $0x0, (%rax)              #  7     0x4006d0  3      OPC=cmpb_m8_imm8    
  jne .L_4006de                  #  8     0x4006d3  2      OPC=jne_label       
  jmpq .L_4006da                 #  9     0x4006d5  2      OPC=jmpq_label      
.L_4006d7:                       #        0x4006d7  0      OPC=<label>         
  movq %rdi, %rax                #  10    0x4006d7  3      OPC=movq_r64_r64    
.L_4006da:                       #        0x4006da  0      OPC=<label>         
  subq %rdi, %rax                #  11    0x4006da  3      OPC=subq_r64_r64    
  retq                           #  12    0x4006dd  1      OPC=retq            
.L_4006de:                       #        0x4006de  0      OPC=<label>         
  addq $0x1, %rax                #  13    0x4006de  4      OPC=addq_r64_imm8   
  testb $0x7, %al                #  14    0x4006e2  2      OPC=testb_al_imm8   
  jne .L_4006d0                  #  15    0x4006e4  2      OPC=jne_label       
  jmpq .L_4006eb                 #  16    0x4006e6  2      OPC=jmpq_label      
.L_4006e8:                       #        0x4006e8  0      OPC=<label>         
  movq %rdi, %rax                #  17    0x4006e8  3      OPC=movq_r64_r64    
.L_4006eb:                       #        0x4006eb  0      OPC=<label>         
  movq $0xfefefefefefefeff, %r9  #  18    0x4006eb  10     OPC=movq_r64_imm64  
  movq $0x8080808080808080, %r8  #  19    0x4006f5  10     OPC=movq_r64_imm64  
  jmpq .L_400704                 #  20    0x4006ff  2      OPC=jmpq_label      
.L_400701:                       #        0x400701  0      OPC=<label>         
  movq %rcx, %rax                #  21    0x400701  3      OPC=movq_r64_r64    
.L_400704:                       #        0x400704  0      OPC=<label>         
  leaq 0x8(%rax), %rcx           #  22    0x400704  4      OPC=leaq_r64_m16    
  movq -0x8(%rcx), %rdx          #  23    0x400708  4      OPC=movq_r64_m64    
  leaq (%rdx,%r9,1), %rsi        #  24    0x40070c  4      OPC=leaq_r64_m16    
  notq %rdx                      #  25    0x400710  3      OPC=notq_r64        
  andq %rsi, %rdx                #  26    0x400713  3      OPC=andq_r64_r64    
  testq %r8, %rdx                #  27    0x400716  3      OPC=testq_r64_r64   
  je .L_400701                   #  28    0x400719  2      OPC=je_label        
  cmpb $0x0, -0x8(%rcx)          #  29    0x40071b  4      OPC=cmpb_m8_imm8    
  jne .L_400725                  #  30    0x40071f  2      OPC=jne_label       
  subq %rdi, %rax                #  31    0x400721  3      OPC=subq_r64_r64    
  retq                           #  32    0x400724  1      OPC=retq            
.L_400725:                       #        0x400725  0      OPC=<label>         
  cmpb $0x0, -0x7(%rcx)          #  33    0x400725  4      OPC=cmpb_m8_imm8    
  jne .L_400733                  #  34    0x400729  2      OPC=jne_label       
  subq %rdi, %rax                #  35    0x40072b  3      OPC=subq_r64_r64    
  addq $0x1, %rax                #  36    0x40072e  4      OPC=addq_r64_imm8   
  retq                           #  37    0x400732  1      OPC=retq            
.L_400733:                       #        0x400733  0      OPC=<label>         
  cmpb $0x0, -0x6(%rcx)          #  38    0x400733  4      OPC=cmpb_m8_imm8    
  jne .L_400741                  #  39    0x400737  2      OPC=jne_label       
  subq %rdi, %rax                #  40    0x400739  3      OPC=subq_r64_r64    
  addq $0x2, %rax                #  41    0x40073c  4      OPC=addq_r64_imm8   
  retq                           #  42    0x400740  1      OPC=retq            
.L_400741:                       #        0x400741  0      OPC=<label>         
  cmpb $0x0, -0x5(%rcx)          #  43    0x400741  4      OPC=cmpb_m8_imm8    
  jne .L_40074f                  #  44    0x400745  2      OPC=jne_label       
  subq %rdi, %rax                #  45    0x400747  3      OPC=subq_r64_r64    
  addq $0x3, %rax                #  46    0x40074a  4      OPC=addq_r64_imm8   
  retq                           #  47    0x40074e  1      OPC=retq            
.L_40074f:                       #        0x40074f  0      OPC=<label>         
  cmpb $0x0, -0x4(%rcx)          #  48    0x40074f  4      OPC=cmpb_m8_imm8    
  jne .L_40075d                  #  49    0x400753  2      OPC=jne_label       
  subq %rdi, %rax                #  50    0x400755  3      OPC=subq_r64_r64    
  addq $0x4, %rax                #  51    0x400758  4      OPC=addq_r64_imm8   
  retq                           #  52    0x40075c  1      OPC=retq            
.L_40075d:                       #        0x40075d  0      OPC=<label>         
  cmpb $0x0, -0x3(%rcx)          #  53    0x40075d  4      OPC=cmpb_m8_imm8    
  jne .L_40076b                  #  54    0x400761  2      OPC=jne_label       
  subq %rdi, %rax                #  55    0x400763  3      OPC=subq_r64_r64    
  addq $0x5, %rax                #  56    0x400766  4      OPC=addq_r64_imm8   
  retq                           #  57    0x40076a  1      OPC=retq            
.L_40076b:                       #        0x40076b  0      OPC=<label>         
  cmpb $0x0, -0x2(%rcx)          #  58    0x40076b  4      OPC=cmpb_m8_imm8    
  jne .L_400779                  #  59    0x40076f  2      OPC=jne_label       
  subq %rdi, %rax                #  60    0x400771  3      OPC=subq_r64_r64    
  addq $0x6, %rax                #  61    0x400774  4      OPC=addq_r64_imm8   
  retq                           #  62    0x400778  1      OPC=retq            
.L_400779:                       #        0x400779  0      OPC=<label>         
  cmpb $0x0, -0x1(%rcx)          #  63    0x400779  4      OPC=cmpb_m8_imm8    
  jne .L_400701                  #  64    0x40077d  2      OPC=jne_label       
  subq %rdi, %rax                #  65    0x40077f  3      OPC=subq_r64_r64    
  addq $0x7, %rax                #  66    0x400782  4      OPC=addq_r64_imm8   
  retq                           #  67    0x400786  1      OPC=retq            
                                                                               
.size func_1, .-func_1

