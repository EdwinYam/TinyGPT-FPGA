// DDR-backed 128 position autoregressive decoder.
module decoder24(input wire clk,rst, input wire [31:0] addr,wd,input wire wr,rd,
 output logic rv,output wire [31:0] hostdata,
 output wire [26:0] ramaddr,output wire reading,input wire stall,dv,input wire [255:0] data,output wire writing,output wire [255:0] kvdata,output wire [7:0] burst);
 localparam IDLE=0,FETCH=1,DECODE=2,STREAM=3,SCALAR=4,WAITDIV=5,MAT=6,ENDOP=7,COMMIT=8,LOAD=9;
 localparam ATT=10,RESTART=11,TAIL=12,SECOND_ATT=13,JOIN_VEC=14;
 logic seq,issue_b,retire_b;
 logic [2:0] step_pipe;
 logic [17:0] seed_b,token_b,best_b,results_b[0:127];
 logic signed [31:0] max_b;
 logic [31:0] sum_b,hashes_b[0:127],maxima_b[0:127];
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
 logic signed [31:0] invs[0:1],gains[0:1],steps[0:1];
 logic [31:0] peaks[0:1];
 wire [31:0] peak=peaks[seq];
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
// XPU companion instruction: group mask, operation, A base, page base.
 logic [31:0] schedule[0:63],link;
 initial $readmemh("schedule.hex",schedule);
 logic [2:0] groups;
 logic replay,fire;
 wire linked=gemv && |(groups & link[31:29]);
 wire swiglu=link[28:27]==2;
 wire [12:0] abase=link[26:14];
 wire [13:0] vr,vw;
 wire busy,dispatch,read_a,select_op,post_scale,write_vec,joined,waiting;
 wire valid=(state==STREAM && idx<len) || (state==MAT && dotdone);
 wire commit=v[10];
 async_queue sched(clk,rst,state==DECODE,linked,commit,valid,len,busy,
                   dispatch,vr,vw,read_a,select_op,post_scale,write_vec,joined,waiting);
 wire [7:0] vecop=select_op?(swiglu?8'd12:8'd11):(gemv?8'd5:op);
 logic [31:0] dispatched,overlap,conflicts,drain,stores,pairs,active_slots;
 wire prof_start = state==IDLE && wr && addr==0 && wd[17:0]<151936 && (!wd[31] || position<127);
 always_ff @(posedge clk)begin
  if(rst)groups<=7;
  else if(state==IDLE && wr && addr==32'h84)groups<=wd[2:0];
  if(state==FETCH)link<=schedule[pc];
  if(rst || prof_start)begin
   dispatched<=0;overlap<=0;conflicts<=0;drain<=0;stores<=0;pairs<=0;active_slots<=0;
  end else begin
   if(dispatch)dispatched<=dispatched+1'b1;
   if(dispatch && state==MAT)overlap<=overlap+1'b1;
   if(waiting && valid)conflicts<=conflicts+1'b1;
   if(state==JOIN_VEC)drain<=drain+1'b1;
   if(write_vec)stores<=stores+1'b1;
   if(joined)pairs<=pairs+1'b1;
   if(dispatch && (fire || replay))active_slots<=active_slots+1'b1;
  end
 end
 vec0 unit1(clk,vecop,1'b0,aa,bb,c,bias,invs[seq],gains[seq],steps[step_pipe[2]],32'sd0,raw_y,raw_part);
 // Scale the SiLU x up result while it is written back, preserving both truncations.
 always_ff @(posedge clk)begin
  factor[0]<=c;
  for(fi=1;fi<7;fi=fi+1)factor[fi]<=factor[fi-1];
  scaled<=$signed(raw_y)*factor[6];pass<=raw_y;
  y<=(op==12 || (post_scale && swiglu))?scaled[47:16]:pass;
  part1<=raw_part;part<=part1;
 end
 // ATT retains the V projection opcode. Only MAT retires interleaved results.
 wire writer=(state==MAT)?retire_b:seq;
 wire attmac,attread; context128 causal(clk,rst,(state==ENDOP&&pc==9)||state==SECOND_ATT,layer,position,commit,writer,seq,pc,outidx,y,av,ai,ay,adone,kvaddr,kvread,writing,kvdata,stall,dv,data,lhs,rhs,products,attmac,attread);
 // Lifetime allocation per sequence. pc27 overwrites the old residual
 // after its read. Gate remains live through the up projection.
 function automatic [12:0] phys(input [14:0] logical_addr);
  case(logical_addr)
   6912:phys=0;
   7808:phys=1792;
   8704:phys=3072;
   default:phys=logical_addr[12:0];
  endcase
 endfunction
 wire [12:0] ra=phys((position!=0 && pc>=10 && pc<=23)?dst:src)+idx;
 wire [14:0] rb=srcb+idx;
 wire [13:0] rc=dispatch?(link[13:0]+vr[13:1]):(gemv?srcb[13:0]:param0[13:0])+idx;
 logic sel; logic [31:0] prof_count[0:63];
 assign hostdata=sel?a:stat;
 wire we=commit && op!=1 && op!=18 && dst!=20480;
 wire [12:0] wa=phys(dst)+outidx;
 (* ramstyle="M10K" *) logic [31:0] scratchA[0:16383],scratchB[0:9727];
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
  c<=(gemv && !read_a)?256:rpage[lane*32+:32];
  bias<=op==15 && srcb<1152 ? rbias[lane*32+:32]:0;
  if(write_vec)scratchA[{vw[0],(abase+vw[13:1])}]<=y;
  else if((we && pc!=33 && pc!=26 && pc!=37 && pc!=7 && pc!=8 && op!=4)||av)
    scratchA[{writer,(av?(13'd5120+ai):wa)}]<=av?ay:y;
  // Only O, up and down are consumed through the second port.
  if(we && (pc==26||pc==33||pc==37))scratchB[{outidx,writer}]<=y;
  a<=scratchA[dispatch?{vr[0],(abase+vr[13:1])}:{seq,ra}];
  b<=scratchB[dispatch?vr:{idx,seq}];dotr<=dot;
  aa<=(gemv && !read_a)?dotr:a;bb<=b;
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
  endcase if(addr[17:12]==2)case(addr[11:9])
   2:stat<=results_b[addr[8:2]];
   4:stat<=hashes_b[addr[8:2]];
   5:stat<=maxima_b[addr[8:2]];
   default:stat<=32'h44350002;
  endcase
  if(addr[17:8]==10'h010) stat<=prof_count[addr[7:2]];
  if(addr[17:8]==10'h011)case(addr[7:2])
   0:stat<=32'h44360001;
   1:stat<=groups;
   2:stat<=dispatched;
   3:stat<=overlap;
   4:stat<=conflicts;
   5:stat<=drain;
   6:stat<=stores;
   7:stat<=pairs;
   8:stat<=active_slots;
   default:stat<=0;
  endcase
 end
 logic [2031:0] packx;
 logic [2047:0] act;
 logic [5:0] grp;
 (* ramstyle="M10K" *) logic [2047:0] vectors[0:127];
 logic [5:0] saved_grp;

 always_ff @(posedge clk) begin
  if(commit && op==4) begin
   packx<={y[15:0],packx[2031:16]};
   if(outidx[6:0]==127) vectors[{seq,outidx[12:7]}]<={y[15:0],packx};
  end
  // At most one complete W4 vector per two DDR return beats.
  saved_grp<=grp;
  act<=vectors[fire?{1'b1,saved_grp}:{1'b0,grp}];
 end
 logic [255:0] lo;
 logic [511:0] vec;
 
 logic eor;
 logic [5:0] beat;
 logic [255:0] scales;
 logic [31:0] scale;
 logic [24:0] headptr;
 assign burst=writing?1:16;
 assign reading=kvread || (state==MAT || state==LOAD || state==TAIL) && issued<limit && (issued-got)<256;
 assign ramaddr=state==ATT?kvaddr:(pc==0?27'h0800000:27'h0700000)+base+issued;
 mac128 mac(clk,state!=MAT,fire||replay,eor,vec,scale,act,dot,dotdone,state==ATT,lhs,rhs,products);
 always_ff @(posedge clk) begin
  fire<=0;replay<=fire;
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
  embaddr<=25'h07a0000+({7'b0,(seq?token_b:token)}<<7)-({7'b0,(seq?token_b:token)}<<4);
  if(state==IDLE && wr && addr==32'h80 && wd<151936)seed_b<=wd[17:0];
  step_pipe<={step_pipe[1:0],issue_b};
  if(state!=MAT)begin issue_b<=0;retire_b<=0;end
  else begin
   if(valid)issue_b<=!issue_b;
   if(commit)retire_b<=!retire_b;
  end
  if(rst) begin seq<=0;seed_b<=785;state<=IDLE;pc<=0;cycles<=0;v<=0;layer<=0;position<=0;total<=0;end
  else begin
   v<={v[9:0],valid};
   if(state!=IDLE)begin cycles<=cycles+1'b1;total<=total+1'b1;end
   if(valid && (!gemv || issue_b))idx<=idx+1'b1;
   if(write_vec && swiglu && mag>peaks[vw[0]])peaks[vw[0]]<=mag;
   if(write_vec && pc==37)hash<={hash[30:0],hash[31]}^y;
   if(commit)begin
    if(!gemv || retire_b)outidx<=outidx+1'b1;
    if(op==1)sum<=sum+part;
    if((op==2 || op==13 || op==12) && mag>peak) peaks[seq]<=mag;
    if(pc==38)hash<={hash[30:0],hash[31]}^y;
    if(op==18 && retire_b)begin
     if($signed(y)>max_b)begin best_b<=seen;max_b<=y;end
     seen<=seen+1'b1;sum_b<={sum_b[30:0],sum_b[31]}^y;
    end else if(op==18)begin
     if($signed(y)>maxlogit)begin best<=seen;maxlogit<=y;end
     logsum<={logsum[30:0],logsum[31]}^y;
    end
   end
   case(state)
    IDLE:if(wr && addr==0 && wd[17:0]<151936 && (!wd[31] || position<127)) begin
     position<=wd[31]?position+1'b1:0;more<=wd[24:18];force_run<=wd[30];total<=0;
     state<=FETCH;pc<=0;token<=wd[17:0];token_b<=seed_b;cycles<=0;matcycles<=0;loadcycles<=0;
     layer<=0;chunk<=0;headptr<=5817728;seen<=0;best<=0;maxlogit<=32'h80000000;logsum<=0;seq<=0;sum_b<=0;best_b<=0;max_b<=32'h80000000;
    end
    ATT:if(adone)begin seq<=!seq;state<=seq?FETCH:SECOND_ATT;end
    SECOND_ATT:state<=ATT;
    RESTART:begin
     state<=FETCH;pc<=0;cycles<=0;matcycles<=0;loadcycles<=0;layer<=0;chunk<=0;
     headptr<=5817728;seen<=0;best<=0;maxlogit<=32'h80000000;logsum<=0;seq<=0;sum_b<=0;best_b<=0;max_b<=32'h80000000;
    end
    FETCH:begin cmd<=code[pc];map<=offsets[layer];state<=DECODE;end
    DECODE:begin
     idx<=0;outidx<=0;sum<=64'd3848291;
     if(pc==38 || (linked && pc==37))hash<=0;
     if(linked && swiglu)begin peaks[0]<=0;peaks[1]<=0;end
     if(op==2 || op==12 || pc==10 || (op==13 && (pc<10 || pc>23)))peaks[seq]<=0;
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
       results_b[position]<=best_b;hashes_b[position]<=sum_b;maxima_b[position]<=max_b;
       results[position]<=best;times[position]<=cycles+1'b1;
       hashes[position]<=logsum;maxima[position]<=maxlogit;
       if(more!=0 && position<127 && (force_run || (best<151643 && best_b<151643)))begin
        position<=position+1'b1;token<=best;token_b<=best_b;more<=more-1'b1;state<=RESTART;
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
     if(op==1)invs[seq]<=scalar;else begin gains[seq]<=scalar;steps[seq]<=step;end
     state<=ENDOP;
    end
    MAT:begin
     matcycles<=matcycles+1'b1;
     if(commit && retire_b && outidx==len-1'b1)state<=got==limit?(linked?JOIN_VEC:ENDOP):TAIL;
    end
    TAIL:if(got==limit)state<=linked?JOIN_VEC:ENDOP;
    JOIN_VEC:if(!busy || joined)state<=ENDOP;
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
     if(linked)pc<=pc+2;
     if(pc==44) head_start<=cycles+1'b1;
     state<=pc==9?ATT:FETCH;
     // Page shared, embedding private. Run scalar and vector ops twice.
     seq<=0;
     if(pc==0)seq<=seq; else if(!seq && pc==1)begin pc<=0;seq<=1;end
     else if(!seq && pc>2 && !gemv && pc!=39 && pc!=40 && pc!=47)begin
      pc<=pc;seq<=1;
     end
    end
    default:state<=IDLE;
   endcase
  end
 end
// D4 v1. 32-bit counts per host command. Sample only after IDLE + 2 clocks.
// Register event enables to isolate the decoder from counter carry chains.
wire active_token = state!=IDLE && state!=RESTART;
wire block_pc = (pc>=2 && pc<=39) || (pc>=49 && pc<=54);
wire matrix_phase = state==MAT || state==TAIL;
wire [63:0] events;
assign events[0] = 0;
assign events[1] = active_token;
assign events[2] = state==DECODE && op==255;
assign events[3] = dv;
assign events[4] = writing && !stall;
assign events[5] = reading && !stall;
assign events[6] = reading && stall;
assign events[7] = writing && stall;
assign events[8] = matrix_phase;
assign events[9] = matrix_phase && dv;
assign events[10] = matrix_phase && !dv && got<limit;
assign events[11] = fire || replay;
assign events[12] = state==ATT;
assign events[13] = state==ATT && dv;
assign events[14] = state==ATT && attmac;
assign events[15] = state==ATT && attread;
assign events[16] = state==LOAD;
assign events[17] = state==LOAD && dv;
assign events[18] = state==STREAM;
assign events[19] = state==WAITDIV;
assign events[20] = active_token && pc<2;
assign events[21] = active_token && block_pc && (pc<=27 || pc==54);
assign events[22] = active_token && block_pc && pc>27 && pc!=54;
assign events[23] = active_token && !block_pc && pc>=2 && pc!=46 && pc!=47;
assign events[24] = active_token && (pc==46 || pc==47);
assign events[25] = matrix_phase && dv && pc==46;
assign events[26] = matrix_phase && dv && (pc==32 || pc==33 || pc==37);
assign events[27] = matrix_phase && dv && pc!=46 && pc!=32 && pc!=33 && pc!=37;
assign events[28] = state==RESTART;
assign events[29] = state==TAIL;
assign events[30] = matrix_phase && !dv && issued>got;
assign events[31] = matrix_phase && dv && beat==0 && (!padded || got<limit-8);
assign events[32] = matrix_phase && pc==32;
assign events[33] = matrix_phase && pc==33;
assign events[34] = matrix_phase && pc==37;
assign events[35] = matrix_phase && pc==7;
assign events[36] = matrix_phase && pc==8;
assign events[37] = matrix_phase && pc==9;
assign events[38] = matrix_phase && pc==26;
assign events[39] = state==ATT && attread && !dv;
logic [63:0] sampled;
logic clear_prof;
always_ff @(posedge clk) begin
 sampled<=events;
 clear_prof<=rst || prof_start;
end
assign prof_count[0]=32'h44340001;
genvar n;
generate
 for(n=1;n<64;n=n+1) begin: counters
  if(n>=40) assign events[n]=active_token && block_pc && layer==n-40;
  always_ff @(posedge clk)
   if(clear_prof) prof_count[n]<=0;
   else if(sampled[n]) prof_count[n]<=prof_count[n]+1'b1;
 end
endgenerate


endmodule
