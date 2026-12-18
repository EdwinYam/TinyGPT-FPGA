module layer0(input wire clk,rst, input wire [31:0] addr,wd,input wire wr,rd,
 output logic rv,output wire [31:0] hostdata,
 output wire [26:0] ramaddr,output wire reading,input wire stall,dv,input wire [255:0] data);
 localparam IDLE=0,FETCH=1,DECODE=2,STREAM=3,SCALAR=4,WAITDIV=5,MAT=6,ENDOP=7,COMMIT=8;
 logic [3:0] state;
 logic [5:0] pc;
 logic [95:0] code[0:63],cmd;
 logic [31:0] coefs[0:17407],biases[0:2047];
 initial begin
  $readmemh("program.hex",code);
  $readmemh("coef.hex",coefs);
  $readmemh("bias.hex",biases);
 end
 wire [7:0] op=cmd[95:88];
 wire [14:0] src=cmd[86:72],srcb=cmd[70:56],dst=cmd[54:40];
 wire [23:0] param0=cmd[39:16];
 wire [12:0] len=cmd[12:0];
 logic pos;
 logic [31:0] cycles,front,matcycles,attention_time,stat;
 logic [12:0] idx,outidx;
 logic [7:0] v;
 logic signed [63:0] sum;
 logic signed [31:0] score,inv,gain;
 logic [31:0] peak;
 wire [31:0] scalar,step;
 wire ready;
 scalar0 unit0(clk,state==SCALAR,op==1,sum,peak,ready,scalar,step);
 wire [31:0] y;
 wire signed [63:0] part;
 logic [31:0] a,b,c,bias;
 vec0 unit1(clk,op,pos,a,b,c,bias,inv,gain,step,score,y,part);
 wire valid=state==STREAM && idx<len;
 wire commit=state==STREAM && v[7];
 wire [14:0] ra=state==IDLE ? addr[16:2] : src+idx;
 wire [14:0] rb=srcb+(op==6?(idx^13'd32):idx);
 wire [14:0] rc=op==6?15'd16448+idx[5:0]:param0[14:0]+idx+((op==0 && pos)?15'd896:15'd0);
 wire [10:0] bi=op==6?11'd1152+idx[5:0]:param0[10:0]+idx[10:0];
 logic sel;
 assign hostdata=sel?a:stat;
 wire dotdone;
 wire [31:0] dot;
 wire we=(state==MAT && dotdone) || (commit && op!=1 && op!=3 && op!=8 && dst!=20480);
 wire [14:0] wa=dst+outidx;
 wire [31:0] value=state==MAT?dot:y;
 (* ramstyle="M10K" *) logic [31:0] scratchA[0:20479],scratchB[0:20479];
 always_ff @(posedge clk) begin
  if(we) begin scratchA[wa]<=value; scratchB[wa]<=value;end
  a<=scratchA[ra]; b<=scratchB[rb]; c<=coefs[rc];bias<=(op==5 && param0>=1152)?0:biases[bi];
  rv<=rd;sel<=addr[17];
  case(addr[5:2])
   0:stat<=32'h424c4b30;
   1:stat<=state;
   2:stat<=cycles;
   3:stat<=front;
   4:stat<=matcycles;
   5:stat<=attention_time;
   6:stat<=pc;
   7:stat<=pos;
   8:stat<=gain;
   9:stat<=step;
   default:stat<=0;
  endcase
 end
 // Pack signed bytes in lane order, then broadcast to the reduction tree.
 logic [1015:0] packx;
 logic [1023:0] act;
 logic [5:0] grp;
 (* ramstyle="M10K" *) logic [1023:0] vectors[0:63];
 always_ff @(posedge clk) begin
  if(commit && op==4) begin
   packx<={y[7:0],packx[1015:8]};
   if(outidx[6:0]==127) vectors[outidx[12:7]]<={y[7:0],packx};
  end
  act<=vectors[grp];
 end
 logic [23:0] issued,got,limit;
 logic [255:0] lo;
 logic [511:0] vec;
 logic fire,eor;
 assign reading=state==MAT && issued<limit && (issued-got)<256;
 assign ramaddr=27'h0800000+param0+issued;
 mac128 mac(clk,state!=MAT,fire,eor,vec,act,dot,dotdone);
 always_ff @(posedge clk) begin
  fire<=0;
  if(state!=MAT) begin issued<=0;got<=0;grp<=0;end
  else begin
   if(reading && !stall) issued<=issued+16;
   if(dv) begin
    got<=got+1'b1;
    if(!got[0]) lo<=data;
    else begin
     vec<={data,lo};fire<=1;eor<=grp==src[5:0]-1'b1;
     grp<=grp==src[5:0]-1'b1 ? 0:grp+1'b1;
    end
   end
  end
 end
 always_ff @(posedge clk) begin
  if(rst) begin state<=IDLE;pc<=0;cycles<=0;pos<=0;v<=0;end
  else begin
   v<={v[6:0],valid};
   if(state!=IDLE) cycles<=cycles+1'b1;
   case(state)
    IDLE:if(wr && addr==0) begin
     state<=FETCH;pc<=0;pos<=wd[0];cycles<=0;matcycles<=0;front<=0;attention_time<=0;
    end
    FETCH:begin cmd<=code[pc];state<=DECODE;end
    DECODE:begin
     idx<=0;outidx<=0;peak<=0;sum<=op==1?64'd3848291:0;
     limit<=src==38?24'd68096:({11'd0,len}<<4)-({11'd0,len}<<1);
     state<=op==255?IDLE:op==15?MAT:STREAM;
    end
    STREAM:begin
     if(valid)idx<=idx+1'b1;
     if(commit) begin
      outidx<=outidx+1'b1;
      if(op==1 || op==8) sum<=sum+part;
      if(op==3 && y>peak) peak<=y;
      if(outidx==len-1'b1)state<=COMMIT;
     end
    end
    COMMIT:begin
     if(op==8) score<=sum>>>19;
     state<=(op==1 || op==3)?SCALAR:ENDOP;
    end
    SCALAR:state<=WAITDIV;
    WAITDIV:if(ready)begin
     if(op==1)inv<=scalar;else gain<=scalar;
     state<=ENDOP;
    end
    MAT:begin
     matcycles<=matcycles+1'b1;
     if(dotdone)begin
      outidx<=outidx+1'b1;
      if(outidx==len-1'b1) state<=ENDOP;
     end
    end
    ENDOP:begin
     if(pc==12)front<=cycles+1'b1;
     if(pc==48)attention_time<=cycles+1'b1;
     pc<=pc+1'b1;state<=FETCH;
    end
    default:state<=IDLE;
   endcase
  end
 end
endmodule

