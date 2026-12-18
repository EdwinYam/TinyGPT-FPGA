from pathlib import Path
import math
def read(p):return Path(p).read_text()
def put(p,s):Path(p).write_text(s)
def rom(p,values):put(p+'.hex',''.join(f'{v:X}\n' for v in values))
rom('angles', [((round(math.cos(t*1e6**(-(j%32)/32))*32768)&131071)<<17)|(round(math.sin(t*1e6**(-(j%32)/32))*32768*(-1 if j<32 else 1))&131071) for t in range(8) for j in range(64)])
rom('exps',[round(65536*math.exp(-j/64)) for j in range(1024)])
rom('recip',[round(65536*256/max(j,256)) for j in range(2048)])
put('seq8.qpf',read('awq.qpf').replace('awq','seq8'))
put('seq8.qsf',read('awq.qsf').replace('full.sv','seqboard.sv').replace('amac.sv','omac.sv').replace('avec.sv','ovec.sv').replace('adec.sv','seqdec.sv')+'\nset_global_assignment -name SYSTEMVERILOG_FILE context8.sv\n')
put('seqboard.sv',read('full.sv').replace('100.000000','110.000000'))
ops=read('aprog.hex').splitlines()
delta=0
for i,n in zip([7,8,9,26,32,33,37],[13328,1904,3808,26656,72352,72352,72352]):
 ops[i]=ops[i][:14]+f'{delta:06X}'+ops[i][20:];delta+=n
put('seqprog.hex','\n'.join(ops)+'\n')
rom('seqmap',[51200+i*delta for i in range(24)]+[0]*8)
d=read('adec.sv')
d='// Eight causal positions. Store new K/V before attention.\n'+d[d.index('module decoder24'):]
d=d.replace('aprog','seqprog').replace('amap','seqmap').replace('51325751','53383031').replace('5626112','6357248').replace("27'h0780000","27'h0700000")
d=d.replace('1015:0','2031:0').replace('1023:0','2047:0').replace('y[7:0],packx','y[15:0],packx').replace('[1015:8]','[2031:16]')
d=d.replace('logic [3:0] state;',"""localparam ATT=10,RESTART=11;
 logic [3:0] state;
 logic [2:0] position,more;
 logic [17:0] results[0:7];
 logic [31:0] total;
 wire av,adone;
 wire [9:0] ai;
 wire [31:0] ay;
 wire wide;
 logic upper;""")
d=d.replace('wire [14:0] ra=',"""context8 causal(clk,rst,state==ENDOP&&pc==9,layer,position,commit,pc,outidx,y,av,ai,ay,adone);
 wire [14:0] ra=""").replace(' : src+idx;', ' : ((position!=0 && pc>=10 && pc<=23)?dst:src)+idx;')
d=d.replace('scratchB[0:20479]','scratchB[0:8191]').replace('if(we) begin scratchA[wa]<=y; scratchB[wa]<=y;end',"""if(we||av)scratchA[av?(15'd5120+ai):wa]<=av?ay:y;
  // Only O, up and down are consumed through the second port.
  if(we && gemv)scratchB[wa[12:0]]<=y;""").replace('scratchB[rb]','scratchB[rb[12:0]]')
d=d.replace('14:stat<=step;',"""14:stat<=step;
   15:stat<=position;
   16:stat<=total;
   17,18,19,20,21,22,23,24:stat<=results[addr[4:2]-3'd1];""")
d=d.replace('grp<=0;beat<=0;', 'grp<=0;beat<=0;upper<=0;').replace('fire<=1;eor<=grp','fire<=1;eor<=(!wide||upper)&&grp').replace('grp<=grp==src','if(wide)upper<=!upper;\n      if(!wide||upper)grp<=grp==src')
d=d.replace('6:pc<=9;','').replace('9:limit<=1904;', '7:limit<=13328;8:limit<=1904;9:limit<=3808;').replace('26:limit<=13328;', '26:limit<=26656;')
d=d.replace('cycles<=0;v<=0;layer<=0;', 'cycles<=0;v<=0;layer<=0;position<=0;total<=0;').replace('if(state!=IDLE) cycles<=cycles+1\'b1;',"""if(state!=IDLE)begin cycles<=cycles+1'b1;total<=total+1'b1;end""")
d=d.replace('wd<151936) begin',"""wd[17:0]<151936 && (!wd[31] || position<7)) begin
     position<=wd[31]?position+1'b1:0;more<=wd[20:18];total<=0;""")
d=d.replace('255:state<=IDLE;',"""255:begin
       results[position]<=best;
       if(more!=0 && position<7 && best<151643)begin
        position<=position+1'b1;token<=best;more<=more-1'b1;state<=RESTART;
       end else state<=IDLE;
      end""")
d=d.replace('    FETCH:begin',"""    ATT:if(adone)state<=FETCH;
    RESTART:begin
     state<=FETCH;pc<=0;cycles<=0;matcycles<=0;loadcycles<=0;layer<=0;chunk<=0;
     headptr<=6357248;seen<=0;best<=0;maxlogit<=32'h80000000;logsum<=0;
    end
    FETCH:begin""").replace('if(pc==44) head_start<=cycles+1\'b1;\n     state<=FETCH;',"""if(pc==44) head_start<=cycles+1'b1;
     state<=pc==9?ATT:FETCH;""")
put('seqdec.sv',d.replace('pc,chunk;', 'pc,chunk; assign wide=pc==9 || pc==26;'))

