// DDR3 stores 24x128 records at byte 0x0d000000. Each record uses
// 32 beats, four {K,V} pairs per beat. Only the active layer is staged.
module context128(input wire clk,rst,start,input wire [4:0] layer,input wire [6:0] pos,
 input wire capture,writer,seq,input wire [5:0] pc,input wire [12:0] ix,input wire signed [31:0] y,
 output logic valid,output logic [9:0] index,output logic signed [31:0] value,output logic done,
 output wire [26:0] addr,output wire rd,wr,output wire [255:0] wd,input wire stall,dv,input wire [255:0] data,
 output wire [575:0] lhs,rhs,input wire [1151:0] products,output wire prof_mac,prof_read);
 function automatic signed [17:0] sat(input signed [39:0] a);
  sat=a>131071?131071:a< -131072?-131072:a[17:0];
 endfunction
 localparam IDLE=0,ROT=1,FLUSH=2,STORE=3,READ=4,QLOAD=5,DOT=6,DRAIN=7,EXP=8,WAITEXP=9,
  DIV=10,SUM=11,LAST=12,DUMP=13,PREP=14;
 logic [3:0] st;
 logic [3:0] head;
 logic [6:0] t;
 logic [5:0] dim;
 logic half;
 logic signed [17:0] raw[0:2047],vv[0:255],qr[0:895],rotated,v1,v2,v3,x1,x2;
 logic [9:0] r,r1,r2,r3;
 logic ro1,ro2,ro3;
 logic signed [34:0] pa,pb;
 logic [33:0] angle[0:4095],cs;
 logic [16:0] expmem[0:1023];
 initial begin $readmemh("rope128.hex",angle);$readmemh("exps.hex",expmem);end
 logic flip;
 logic [107:0] packkv;
 wire [143:0] line={rotated,v3,packkv};
 wire fill=ro3 && r3>=896 && r3[1:0]==3;
 (* ramstyle="logic" *) logic [143:0] pending[0:31];
 logic [4:0] wp;
 logic [12:0] issued,got;
 wire [12:0] limit={1'b0,pos,5'd0};
 wire [26:0] bank=(seq?27'h698000:27'h680000)+{layer,12'd0};
 assign addr=bank+(st==STORE?{pos,wp}:issued);
 assign wr=st==STORE;
 assign wd={112'd0,pending[wp]};
 assign rd=st==READ && issued<limit && issued-got<192;
 // Current entry bypasses the write queue. All earlier positions come from DDR.
 wire incoming=st==READ && dv;
 wire [11:0] offset=fill?{pos,r3[6:2]}:got[11:0];
 wire [143:0] row=fill?line:data[143:0];
 logic [1151:0] query;
 logic signed [17:0] qword;
 logic qvalid;
 logic [6:0] expidx;
 logic [16:0] weights[0:127],expval,inv;
 logic [23:0] denom;
 logic [15:0] divisor;
 logic [16:0] remn;
 logic [4:0] cnt;
 wire ge=remn>=divisor;
 wire [16:0] diff=ge?remn-divisor:remn;
 logic [33:0] scaled;
 logic [16:0] coeff;
 logic [8:0] readptr;
 logic [6:0] vt;
 logic [3:0] sv,sl;
 logic [8:0] step;
 logic [9:0] dp;
 logic signed [43:0] tree[0:4][0:15];
 logic signed [43:0] dotacc;
 logic signed [31:0] score,mx,scores[0:127];
 logic [6:0] si;
 logic ready;
 logic [6:0] di;
 logic [31:0] gap;
 logic [6:0] ei;
 logic exp1,exp2;
 logic signed [43:0] accum[0:31];
 logic [1023:0] result;
 logic [575:0] qpart;
 logic dotread;
 wire [8:0] loc=st==DOT?{step[7:1],(head>=7),step[0]}:{vt,(head>=7),half};
 genvar i,j;
 generate
 for(i=0;i<32;i=i+1)begin:lanes
  (* ramstyle="M10K" *) logic [35:0] scratch[0:511];
  logic [35:0] pairkv;
  always_ff @(posedge clk)begin
   if((fill||incoming) && offset[2:0]==i/4)scratch[offset[11:3]]<=row[36*(i%4)+:36];
   pairkv<=scratch[loc];
   if(st==PREP)accum[i]<=0;
   else if(sv[3])accum[i]<=accum[i]+$signed(products[36*i+:36]);
  end
  assign lhs[18*i+:18]=dotread?qpart[18*i+:18]:{1'b0,coeff};
  assign rhs[18*i+:18]=dotread?pairkv[35:18]:pairkv[17:0];
 end
 for(i=0;i<16;i=i+1)begin:a0
  always_ff @(posedge clk)tree[0][i]<=$signed(products[72*i+:36])+$signed(products[72*i+36+:36]);
 end
 for(j=1;j<5;j=j+1)begin:levels
  for(i=0;i<(16>>j);i=i+1)begin:nodes
   always_ff @(posedge clk)tree[j][i]<=tree[j-1][2*i]+tree[j-1][2*i+1];
  end
 end
 endgenerate
 integer b;
 always_ff @(posedge clk)begin
  if(capture && (pc==7||pc==8))raw[{writer,(pc==7?ix[9:0]:10'd896+ix[6:0])}]<=sat(y>>>6);
  if(capture && pc==9)vv[{writer,ix[6:0]}]<=sat(y>>>4);
  x1<=raw[{seq,r}];x2<=raw[{seq,r^10'd32}];v1<=vv[{seq,r[6:0]}];
  cs<=angle[{pos,r[4:0]}];flip<=r[5];
  pa<=x1*$signed(cs[33:17]);pb<=x2*$signed(cs[16:0]);v2<=v1;
  r1<=r;r2<=r1;r3<=r2;ro1<=st==ROT;ro2<=ro1;ro3<=ro2;
  rotated<=sat(($signed(pa)+(r2[5]?$signed(pb):-$signed(pb)))>>>15);v3<=v2;
  if(ro3 && r3<896)qr[r3]<=rotated;
  packkv<={rotated,v3,packkv[107:36]};
  if(fill)pending[r3[6:2]]<=line;
  qword<=qr[{head,dim}];qvalid<=st==QLOAD;
  if(qvalid)query<={qword,query[1151:18]};
  qpart<=step[0]?query[1151:576]:query[575:0];
  dotread<=st==DOT;
  // Shared multiplier has registered operands and registered product.
  dp<={dp[8:0],st==DOT};
  ready<=0;
  if(dp[7])begin
   if(!di[0])dotacc<=tree[4][0];
   else begin score<=(dotacc+tree[4][0])>>>17;ready<=1;end
   di<=di+1'b1;
  end
  gap<=mx-scores[t];ei<=t;exp1<=st==EXP;
  expval<=expmem[gap>=1024?1023:gap[9:0]];expidx<=ei;exp2<=exp1;
  scaled<=weights[t]*inv;
  coeff<=(scaled+32768)>>16;
  vt<=t;
  sv<={sv[2:0],st==SUM};sl<={sl[2:0],t==pos};
  valid<=0;done<=0;
  if(rst)begin
   st<=IDLE;ro1<=0;ro2<=0;ro3<=0;qvalid<=0;dp<=0;sv<=0;ready<=0;exp1<=0;exp2<=0;
  end else begin
   if(ready)begin
    scores[si]<=score;if(score>mx)mx<=score;
    if(si==pos)begin st<=EXP;t<=0;denom<=0;end
    si<=si+1'b1;
   end
   if(exp2)begin
    weights[expidx]<=expval;denom<=denom+expval;
    if(expidx==pos)st<=DIV;
   end
   if(sv[3] && sl[3])begin st<=DUMP;dim<=0;end
   case(st)
    IDLE:if(start)begin st<=ROT;r<=0;head<=0;issued<=0;got<=0;end
    ROT:if(r==1023)st<=FLUSH;else r<=r+1'b1;
    FLUSH:if(fill && r3==1023)begin wp<=0;st<=STORE;end
    STORE:if(!stall)begin
     wp<=wp+1'b1;
     if(wp==31)begin
      if(pos==0)begin done<=1;st<=IDLE;end
      else st<=READ;
     end
    end
    READ:begin
     if(rd&&!stall)issued<=issued+16;
     if(dv)begin got<=got+1'b1;if(got+1'b1==limit)begin st<=QLOAD;dim<=0;end end
    end
    QLOAD:begin
     dim<=dim+1'b1;di<=0;si<=0;step<=0;mx<=32'h80000000;
     if(dim==63)st<=15;
    end
    15:st<=DOT;
    DOT:begin step<=step+1'b1;if(step[7:0]=={pos,1'b1})st<=DRAIN;end
    EXP:begin if(t==pos)st<=WAITEXP;else t<=t+1'b1;end
    WAITEXP:begin cnt<=0;remn<=256;inv<=0;end
    DIV:begin
     if(cnt==0)divisor<=pos<8 && denom>=524288?2047:denom[23:8];
     else begin remn<=diff<<1;inv<={inv[15:0],ge};end
     cnt<=cnt+1'b1;
     if(cnt==17)begin inv<={inv[15:0],ge}+((diff<<1)>divisor || ((diff<<1)==divisor && ge));half<=0;st<=PREP;end
    end
    PREP:begin t<=0;st<=SUM;end
    SUM:if(t==pos)st<=LAST;else t<=t+1'b1;
    DUMP:begin
     if(dim==0)for(b=0;b<32;b=b+1)result[b*32+:32]<=accum[b][43:12];
     else begin
      valid<=1;index<={head,half,5'b0}+dim-1'b1;value<=result[31:0];result<=result>>32;
     end
     dim<=dim+1'b1;
     if(dim==32)begin
      dim<=0;
      if(!half)begin half<=1;st<=PREP;end
      else if(head==13)begin done<=1;st<=IDLE;end
      else begin head<=head+1'b1;st<=QLOAD;end
     end
    end
    default:;
   endcase
  end
 end
assign prof_mac=st==DOT || st==SUM; assign prof_read=st==READ;
endmodule
