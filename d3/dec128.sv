// DDR-backed 128 position autoregressive decoder.
module decoder24(input wire clk,rst, input wire [31:0] addr,wd,input wire wr,rd,
 output logic rv,output wire [31:0] hostdata,
 output wire [26:0] ramaddr,output wire reading,input wire stall,dv,input wire [255:0] data,output wire writing,output wire [255:0] kvdata,output wire [7:0] burst);
 localparam IDLE=0,FETCH=1,DECODE=2,STREAM=3,SCALAR=4,WAITDIV=5,MAT=6,ENDOP=7,COMMIT=8,LOAD=9;
 localparam ATT=10,RESTART=11,TAIL=12;
 logic [3:0] state;
 logic [6:0] position,more;
 logic [17:0] results[0:127];
 logic [31:0] times[0:127],hashes[0:127],maxima[0:127];
 logic force_run;
 wire [26:0] kvaddr;
 wire kvread;
 wire [575:0] lhs,rhs;
 wire [1151:0] products;
 logic [31:0] total;
 wire av,adone;
 wire [9:0] ai;
 wire [31:0] ay;
 wire wide;
 logic upper;
 wire padded;
 logic [5:0] pc,chunk; assign wide=0; assign padded=pc==7||pc==8||pc==9||pc==26||(pc==46&&chunk==37);
 logic [4:0] layer;
 logic [17:0] token,seen,best;
 logic signed [31:0] maxlogit;
 logic [31:0] hash,layerhash[0:23],logsum;
 logic [95:0] code[0:63],cmd;
 logic [47:0] offsets[0:23],map;
 initial begin
  $readmemh("fastprog.hex",code);
  $readmemh("fastmap.hex",offsets);
 end
 wire [7:0] op=cmd[95:88];
 wire [14:0] src=cmd[86:72],srcb=cmd[70:56],dst=cmd[54:40];
 wire [23:0] param0=cmd[39:16];
 wire [12:0] len=(op==18 && chunk==37)?13'd384:cmd[12:0];
 logic [31:0] cycles,layers_end,head_start,matcycles,loadcycles,stat;
 logic [12:0] idx,outidx;
 logic [10:0] v;
 logic signed [63:0] sum;
 logic signed [31:0] inv,gain;
 logic [31:0] peak;
 wire [31:0] scalar,step;
 wire ready;
 scalar0 unit0(clk,state==SCALAR,op==1,sum,peak,ready,scalar,step);
 wire [31:0] raw_y;
 logic signed [31:0] factor[0:6];
 logic signed [63:0] scaled;
 logic [31:0] pass;
 logic [31:0] y;
 logic signed [63:0] part1,part;
 wire signed [63:0] raw_part;
 integer fi;

 wire dotdone;
 wire [31:0] dot;
 wire gemv=op==15 || op==18;
 logic [31:0] a,b,c,bias,aa,bb,dotr;
 wire [7:0] vecop=gemv?8'd5:op;
 vec0 unit1(clk,vecop,1'b0,aa,bb,c,bias,inv,gain,step,32'sd0,raw_y,raw_part);
 // Scale the SiLU x up result while it is written back, preserving both truncations.
 always_ff @(posedge clk)begin
  factor[0]<=c;
  for(fi=1;fi<7;fi=fi+1)factor[fi]<=factor[fi-1];
  scaled<=$signed(raw_y)*factor[6];pass<=raw_y;
  y<=op==12?scaled[47:16]:pass;
  part1<=raw_part;part<=part1;
 end
 wire valid=(state==STREAM && idx<len) || (state==MAT && dotdone);
 wire commit=v[10];
 context128 causal(clk,rst,state==ENDOP&&pc==9,layer,position,commit,pc,outidx,y,av,ai,ay,adone,kvaddr,kvread,writing,kvdata,stall,dv,data,lhs,rhs,products);
 wire [14:0] ra=state==IDLE ? addr[16:2] : ((position!=0 && pc>=10 && pc<=23)?dst:src)+idx;
 wire [14:0] rb=srcb+idx;
 wire [13:0] rc=(gemv?srcb[13:0]:param0[13:0])+idx;
 logic sel;
 assign hostdata=sel?a:stat;
 wire we=commit && op!=1 && op!=18 && dst!=20480;
 wire [14:0] wa=dst+outidx;
 (* ramstyle="M10K" *) logic [31:0] scratchA[0:20479],scratchB[0:8191];
 logic [23:0] issued,got,limit;
 logic [24:0] base;
 // Separate bias memory mirrors the bias portion of each 64 KiB page.
 logic [255:0] page[0:2047],biaspage[0:255];
 logic [255:0] rpage,rbias;
 logic [2:0] lane;
 logic [31:0] lh;
 always_ff @(posedge clk) begin
  if(state==LOAD && dv) begin
   page[got[10:0]]<=data;
   if(got>=1856) biaspage[got[7:0]-8'd64]<=data;
  end
  rpage<=page[rc[13:3]];rbias<=biaspage[rc[10:3]];lane<=rc[2:0];
  c<=gemv?256:rpage[lane*32+:32];
  bias<=op==15 && srcb<1152 ? rbias[lane*32+:32]:0;
  if(we||av)scratchA[av?(15'd5120+ai):wa]<=av?ay:y;
  // Only O, up and down are consumed through the second port.
  if(we && gemv)scratchB[wa[12:0]]<=y;
  a<=scratchA[ra];b<=scratchB[rb[12:0]];dotr<=dot;
  aa<=gemv?dotr:a;bb<=b;
  rv<=rd;sel<=addr[17];
  case(addr[6:2])
   0:stat<=32'h4B563132;
   1:stat<=state;
   2:stat<=cycles;
   3:stat<=layers_end;
   4:stat<=head_start;
   5:stat<=matcycles;
   6:stat<=pc;
   7:stat<=layer;
   8:stat<=seen;
   9:stat<=best;
   10:stat<=maxlogit;
   11:stat<=logsum;
   12:stat<=loadcycles;
   13:stat<=token;
   14:stat<=step;
   15:stat<=position;
   16:stat<=total;
   17,18,19,20,21,22,23,24:stat<=results[addr[4:2]-3'd1];
   default:stat<=0;
  endcase
  if(addr[8]) stat<=layerhash[addr[6:2]];
  case(addr[11:9])
   2:stat<=results[addr[8:2]];
   3:stat<=times[addr[8:2]];
   4:stat<=hashes[addr[8:2]];
   5:stat<=maxima[addr[8:2]];
   default:;
  endcase
 end
 logic [2031:0] packx;
 logic [2047:0] act;
 logic [5:0] grp;
 (* ramstyle="M10K" *) logic [2047:0] vectors[0:63];
 always_ff @(posedge clk) begin
  if(commit && op==4) begin
   packx<={y[15:0],packx[2031:16]};
   if(outidx[6:0]==127) vectors[outidx[12:7]]<={y[15:0],packx};
  end
  act<=vectors[grp];
 end
 logic [255:0] lo;
 logic [511:0] vec;
 
 logic fire,eor;
 logic [5:0] beat;
 logic [255:0] scales;
 logic [31:0] scale;
 logic [24:0] headptr;
 assign burst=writing?1:16;
 assign reading=kvread || (state==MAT || state==LOAD || state==TAIL) && issued<limit && (issued-got)<256;
 assign ramaddr=state==ATT?kvaddr:(pc==0?27'h0800000:27'h0700000)+base+issued;
 mac128 mac(clk,state!=MAT,fire,eor,vec,scale,act,dot,dotdone,state==ATT,lhs,rhs,products);
 always_ff @(posedge clk) begin
  fire<=0;
  if(state!=MAT && state!=LOAD && state!=TAIL) begin issued<=0;got<=0;grp<=0;beat<=0;upper<=0;end
  else begin
   if(reading && !stall) issued<=issued+16;
   if(dv) begin
    got<=got+1'b1;
    if(state==MAT && (!padded || got<limit-8))begin
     
     beat<=beat==32?0:beat+1'b1;
     if(beat==0) scales<=data;
     else if(beat[0]) lo<=data;
     else begin
      vec<={data,lo};scale<={5'd8,({15'b0,scales[11:0]}<<scales[15:12])};scales<=scales>>16;fire<=1;eor<=(!wide||upper)&&grp==src[5:0]-1'b1;
      if(wide)upper<=!upper;
      if(!wide||upper)grp<=grp==src[5:0]-1'b1 ? 0:grp+1'b1;
     end
    end
   end
  end
 end
 wire [31:0] mag=y[31]?(~y+1'b1):y;
 logic [24:0] embaddr;
 always_ff @(posedge clk) begin
  embaddr<=25'h07a0000+({7'b0,token}<<7)-({7'b0,token}<<4);
  if(rst) begin state<=IDLE;pc<=0;cycles<=0;v<=0;layer<=0;position<=0;total<=0;end
  else begin
   v<={v[9:0],valid};
   if(state!=IDLE)begin cycles<=cycles+1'b1;total<=total+1'b1;end
   if(valid)idx<=idx+1'b1;
   if(commit)begin
    outidx<=outidx+1'b1;
    if(op==1)sum<=sum+part;
    if((op==2 || op==13 || op==12) && mag>peak) peak<=mag;
    if(pc==38)hash<={hash[30:0],hash[31]}^y;
    if(op==18)begin
     if($signed(y)>maxlogit)begin best<=seen;maxlogit<=y;end
     seen<=seen+1'b1;logsum<={logsum[30:0],logsum[31]}^y;
    end
   end
   case(state)
    IDLE:if(wr && addr==0 && wd[17:0]<151936 && (!wd[31] || position<127)) begin
     position<=wd[31]?position+1'b1:0;more<=wd[24:18];force_run<=wd[30];total<=0;
     state<=FETCH;pc<=0;token<=wd[17:0];cycles<=0;matcycles<=0;loadcycles<=0;
     layer<=0;chunk<=0;headptr<=5817728;seen<=0;best<=0;maxlogit<=32'h80000000;logsum<=0;
    end
    ATT:if(adone)state<=FETCH;
    RESTART:begin
     state<=FETCH;pc<=0;cycles<=0;matcycles<=0;loadcycles<=0;layer<=0;chunk<=0;
     headptr<=5817728;seen<=0;best<=0;maxlogit<=32'h80000000;logsum<=0;
    end
    FETCH:begin cmd<=code[pc];map<=offsets[layer];state<=DECODE;end
    DECODE:begin
     idx<=0;outidx<=0;sum<=64'd3848291;
     if(pc==38)hash<=0;
     if(op==2 || op==12 || pc==10 || (op==13 && (pc<10 || pc>23)))peak<=0;
     if(pc==2)base<=25'h0+{layer,11'b0};
     else if(pc==0)base<=embaddr;
     else if(pc==45)base<=param0+{chunk,9'b0};
     else if(op==18)base<=headptr;
     else if(op==15)base<=param0+map[23:0];
     else base<=param0;
     if(gemv)begin
      case(pc)
       7:limit<=12944;8:limit<=1856;9:limit<=1856;
       26:limit<=12944;
       46:limit<=chunk==37?5552:59136;
       default:limit<=70224;
      endcase
     end
     else limit<=pc==45 && chunk==37 ? 48:len;
     case(op)
      255:begin
       results[position]<=best;times[position]<=cycles+1'b1;
       hashes[position]<=logsum;maxima[position]<=maxlogit;
       if(more!=0 && position<127 && (force_run || best<151643))begin
        position<=position+1'b1;token<=best;more<=more-1'b1;state<=RESTART;
       end else state<=IDLE;
      end
      15,18:state<=MAT;
      16,17:state<=LOAD;
      3:state<=SCALAR;
      20,22:state<=ENDOP;
      default:state<=STREAM;
     endcase
    end
    LOAD:begin
     loadcycles<=loadcycles+1'b1;
     if(dv && got==limit-1'b1)state<=ENDOP;
    end
    STREAM:if(commit && outidx==len-1'b1)state<=COMMIT;
    COMMIT:state<=op==1?SCALAR:ENDOP;
    SCALAR:state<=WAITDIV;
    WAITDIV:if(ready)begin
     if(op==1)inv<=scalar;else gain<=scalar;
     state<=ENDOP;
    end
    MAT:begin
     matcycles<=matcycles+1'b1;
     if(commit && outidx==len-1'b1)state<=got==limit?ENDOP:TAIL;
    end
    TAIL:if(got==limit)state<=ENDOP;
    ENDOP:begin
     if(pc==39)begin
      layerhash[layer]<=hash;
      if(layer==23)begin pc<=40;layers_end<=cycles+1'b1;end
      else begin layer<=layer+1'b1;pc<=2;end
     end else if(pc==47 && chunk<37)begin chunk<=chunk+1'b1;pc<=46;headptr<=headptr+59136;end
     else case(pc)
      4:pc<=54;54:pc<=5;6:pc<=position==0?8:7;
      29:pc<=52;52:pc<=30;32:pc<=49;51:pc<=33;
      34:pc<=35;42:pc<=55;55:pc<=43;44:pc<=46;
      default:pc<=pc+1'b1;
     endcase
     if(pc==44) head_start<=cycles+1'b1;
     state<=pc==9?ATT:FETCH;
    end
    default:state<=IDLE;
   endcase
  end
 end
endmodule
