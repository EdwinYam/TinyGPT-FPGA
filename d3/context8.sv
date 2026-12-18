// One active sequence. Q,K in Q8.10, V in Q6.12. Scores use 1/64 units.
// Split-half RoPE with theta 1e6. LUT softmax subtracts each head maximum.
module context8(input wire clk,rst,start, input wire [4:0] layer,input wire [2:0] pos,
 input wire capture,input wire [5:0] pc,input wire [12:0] ix,input wire signed [31:0] y,
 output logic valid,output logic [9:0] index,output logic signed [31:0] value,output logic done);
 function automatic signed [17:0] sat(input signed [39:0] a);
  sat=a>131071?131071:a< -131072?-131072:a[17:0];
 endfunction
 logic signed [17:0] raw[0:1023],vv[0:127],qr[0:895];
 logic [35:0] cache[0:24575];
 logic [33:0] angle[0:511];
 logic [16:0] expmem[0:1023],recip[0:2047];
 initial begin
  $readmemh("angles.hex",angle);
  $readmemh("exps.hex",expmem);
  $readmemh("recip.hex",recip);
 end
 localparam IDLE=0,ROT=1,FLUSH=2,DOT=3,DRAIN=4,EXP=5,WAITEXP=6,INV=7,NORM=8,SUM=9,LAST=10;
 logic [3:0] st;
 logic [9:0] r,r1,r2,r3;
 logic ro1,ro2,ro3;
 logic signed [17:0] x1,x2,v1,v2,v3,rotated;
 logic [33:0] cs;
 logic signed [34:0] pa,pb;
 logic [3:0] head;
 logic [5:0] dim;
 logic [2:0] t;
 wire [14:0] ca={layer,t,(head>=7),dim};
 wire [14:0] cw={layer,pos,r3[6:0]};
 logic [35:0] kv;
 logic signed [17:0] q;
 logic [16:0] prob[0:7],wt,ex,inv;
 logic signed [31:0] scores[0:7],mx;
 logic [19:0] denom;
 logic [2:0] ti,tj;
 logic exv;
 logic signed [31:0] saved_score;
 logic finished_dot,finished_head;
 logic signed [35:0] prod;
 logic signed [43:0] acc;
 wire signed [43:0] plusprod=acc+prod;
 wire signed [31:0] score=plusprod>>>17;
 logic d1,d2,s1,s2,ld1,ld2,ls1,ls2;
 logic [5:0] dim1,dim2;
 wire [31:0] gap=mx-scores[t];
 always_ff @(posedge clk)begin
  if(capture && (pc==7||pc==8))raw[pc==7?ix[9:0]:896+ix[6:0]]<=sat(y>>>6);
  if(capture && pc==9)vv[ix[6:0]]<=sat(y>>>4);
  x1<=raw[r];x2<=raw[r^10'd32];v1<=vv[r[6:0]];
  cs<=angle[{pos,r[5:0]}];
  pa<=x1*$signed(cs[33:17]);pb<=x2*$signed(cs[16:0]);v2<=v1;
  rotated<=sat(($signed(pa)+$signed(pb))>>>15);v3<=v2;
  r1<=r;r2<=r1;r3<=r2;ro1<=st==ROT;ro2<=ro1;ro3<=ro2;
  if(ro3 && r3<896)qr[r3]<=rotated;
  if(ro3 && r3>=896)cache[cw]<={rotated,v3};
  kv<=cache[ca];q<=qr[{head,dim}];wt<=prob[t];
  d1<=st==DOT;d2<=d1;s1<=st==SUM;s2<=s1;
  ld1<=dim==63;ld2<=ld1;ls1<=t==pos;ls2<=ls1;
  dim1<=dim;dim2<=dim1;ti<=t;tj<=ti;
  prod<=(d1?q:$signed({1'b0,wt}))*(d1?$signed(kv[35:18]):$signed(kv[17:0]));
  ex<=expmem[gap>=1024?1023:gap[9:0]];exv<=st==EXP;
  inv<=recip[denom>=524288?2047:denom[18:8]];
  saved_score<=score;
  finished_dot<=!rst && d2 && ld2;
  finished_head<=tj==pos;
  valid<=0;done<=0;
  if(rst)begin st<=IDLE;d1<=0;d2<=0;s1<=0;s2<=0;ro1<=0;ro2<=0;ro3<=0;exv<=0;end
  else begin
   if(d2||s2)acc<=plusprod;
   if(d2 && ld2)begin
    scores[tj]<=score;acc<=0;
   end
   // Register the scaled result before comparing to the running maximum.
   if(finished_dot)begin
    if(saved_score>mx)mx<=saved_score;
    if(finished_head)begin st<=EXP;t<=0;denom<=0;end
   end
   if(exv)begin prob[ti]<=ex;denom<=denom+ex;end
   if(s2 && ls2)begin
    valid<=1;index<={head,dim2};value<=plusprod>>>12;acc<=0;
    if(dim2==63)begin
     if(head==13)begin done<=1;st<=IDLE;end
     else begin head<=head+1'b1;st<=DOT;t<=0;dim<=0;mx<=32'h80000000;end
    end
   end
   case(st)
    IDLE:if(start)begin st<=ROT;r<=0;acc<=0;head<=0;mx<=32'h80000000;end
    ROT:if(r==1023)st<=FLUSH;else r<=r+1'b1;
    FLUSH:if(ro3&&r3==1023)begin
      dim<=0;t<=0;
      if(pos==0)begin done<=1;st<=IDLE;end else st<=DOT;
    end
    DOT:if(dim==63)begin dim<=0;if(t==pos)st<=DRAIN;else t<=t+1'b1;end else dim<=dim+1'b1;
    EXP:if(t==pos)st<=WAITEXP;else t<=t+1'b1;
    WAITEXP:begin st<=INV;t<=0;end
    INV:st<=NORM;
    NORM:begin
     prob[t]<=(prob[t]*inv+34'd32768)>>16;
     if(t==pos)begin t<=0;dim<=0;st<=SUM;end else t<=t+1'b1;
    end
    SUM:if(t==pos)begin t<=0;if(dim==63)st<=LAST;else dim<=dim+1'b1;end else t<=t+1'b1;
    default: ;
   endcase
  end
 end
endmodule


