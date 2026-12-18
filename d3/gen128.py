from pathlib import Path
import math
def read(p):return Path(p).read_text()
def put(p,s):Path(p).write_text(s)
put('rope128.hex',''.join(f'{(round(math.cos(a)*32768)&131071)*131072+(round(math.sin(a)*32768)&131071):09X}\n' for t in range(128) for j in range(32) for a in [t*1e6**(-j/32)]))
put('ddr128.qpf',read('fast8.qpf').replace('fast8','ddr128'))
put('ddr128.qsf',read('fast8.qsf').replace('seqboard.sv','board128.sv').replace('omac.sv','shared128.sv').replace('fastdec.sv','dec128.sv').replace('context8.sv','context128.sv'))
put('board128.sv',read('seqboard.sv').replace('wire [255:0] data;', 'wire [255:0] data,kvdata;wire writing;wire [7:0] burst;').replace('reading,stall,dv,data);','reading,stall,dv,data,writing,kvdata,burst);').replace("BURSTCOUNT(8'd16)","BURSTCOUNT(burst)").replace("WRITE(1'b0)","WRITE(writing)").replace("WRITEDATA(256'd0)","WRITEDATA(kvdata)"))
m=read('omac.sv').replace('output logic done);','''output logic done,
 input wire attention,input wire [575:0] lhs,rhs,output wire [1151:0] products);''')
m=m.replace('logic signed [20:0] mul','wire signed [20:0] mul').replace(' integer k;',""" logic val0,last0;
 logic signed [31:0] sc0;
 integer k;""").replace("sc[0]<={5'b0,scale[26:0]};","val0<=valid&&!rst;last0<=last;sc0<={5'b0,scale[26:0]};sc[0]<=sc0;").replace('v[6:0],valid','v[6:0],val0').replace('e[6:0],last','e[6:0],last0')
m=m.replace('  always_ff @(posedge clk) mul[i]<=centered*$signed(x[16*i+:16]);',"""  if(i<32)begin:shared
   logic signed [17:0] a,b;
   logic signed [35:0] p;
   always_ff @(posedge clk)begin
    a<=attention?lhs[18*i+:18]:{{13{centered[4]}},centered};
    b<=attention?rhs[18*i+:18]:{{2{x[16*i+15]}},x[16*i+:16]};
    p<=a*b;
   end
   assign products[36*i+:36]=p;
   assign mul[i]=p[20:0];
  end else begin:fixedlane
   logic signed [4:0] a;
   logic signed [15:0] b;
   logic signed [20:0] p;
   always_ff @(posedge clk)begin a<=centered;b<=x[16*i+:16];p<=a*b;end
   assign mul[i]=p;
  end""")
put('shared128.sv',m)
d=read('fastdec.sv').replace('// Eight causal positions. Store new K/V before attention.','// DDR-backed 128 position autoregressive decoder.').replace('input wire [255:0] data);','input wire [255:0] data,output wire writing,output wire [255:0] kvdata,output wire [7:0] burst);')
d=d.replace('[2:0] position,more','[6:0] position,more').replace('results[0:7];','''results[0:127];
 logic [31:0] times[0:127],hashes[0:127],maxima[0:127];
 logic force_run;
 wire [26:0] kvaddr;
 wire kvread;
 wire [575:0] lhs,rhs;
 wire [1151:0] products;''').replace('context8 causal','context128 causal').replace('av,ai,ay,adone);','av,ai,ay,adone,kvaddr,kvread,writing,kvdata,stall,dv,data,lhs,rhs,products);')
d=d.replace('46383031','4B563132').replace('if(addr[8]) stat<=layerhash[addr[6:2]];',"""if(addr[8]) stat<=layerhash[addr[6:2]];
  case(addr[11:9])
   2:stat<=results[addr[8:2]];
   3:stat<=times[addr[8:2]];
   4:stat<=hashes[addr[8:2]];
   5:stat<=maxima[addr[8:2]];
   default:;
  endcase""").replace('assign reading=(state==MAT','assign burst=writing?1:16;\n assign reading=kvread || (state==MAT').replace('assign ramaddr=(pc==0','assign ramaddr=state==ATT?kvaddr:(pc==0').replace('act,dot,dotdone);','act,dot,dotdone,state==ATT,lhs,rhs,products);')
d=d.replace('position<7','position<127').replace('more<=wd[20:18];','more<=wd[24:18];force_run<=wd[30];').replace('results[position]<=best;',"""results[position]<=best;times[position]<=cycles+1'b1;
       hashes[position]<=logsum;maxima[position]<=maxlogit;""").replace('&& best<151643','&& (force_run || best<151643)')
put('dec128.sv',d)

