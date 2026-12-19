// Streaming fixed-point vector operations. Q16.16 except raw GEMV,
// symmetric int8 vectors, Q8.24 row scales, and the Q24 activation step.
module vec0(input wire clk, input wire [7:0] op,input wire pos,
 input wire signed [31:0] a,b,c,bias,inv,gain,step,
 input wire signed [31:0] score,output logic signed [31:0] y,
 output logic signed [63:0] reduction);
 logic [31:0] sig[0:4095];
 initial $readmemh("sigmoid.hex",sig);
 wire signed [31:0] arg=(op==9)?score:a;
 wire [11:0] lutaddr=arg< -1048576 ? 0 : arg>=1048576 ? 4095 : (arg[20:9]^12'h800);
 logic signed [31:0] s,x,z,h,k;
 logic signed [31:0] m,n,t,u,adder;
 logic signed [63:0] p,preg,acc,addq,q,qreg,rpass,rpass2;
 logic signed [31:0] factor,extra,m2,n2;
 logic signed [31:0] relay,relay2;
 logic [7:0] op1,op2,op3,op4,op5,op6;
 always_ff @(posedge clk) begin
  // Carry the operation with every shared vector pipeline slot.
  op1<=op;op2<=op1;op3<=op2;op4<=op3;op5<=op4;op6<=op5;
  // 1: lookup
  s<=sig[lutaddr]; x<=a;z<=b;h<=c;k<=bias;
  // 2: operands
  m<=x;n<=0;t<=0;u<=0;adder<=0;
  case(op1)
   0: adder<=h;
   1: n<=x;
   2: begin n<=inv;t<=h;end
   3: adder<=x<0 ? -x:x;
   4: n<=gain;
   5: begin n<=h;t<=step;adder<=k;end
   6: begin n<=pos?h:65536;t<=z;u<=pos?k:0;end
   7: adder<=pos?x-z:0;
   8: n<=z;
   9: begin m<=pos?x-z:0;n<=s;adder<=pos?z:x;end
   10: adder<=x;
   11: adder<=x+z;
   13: begin n<=h;t<=65536;end
   12: begin n<=s;t<=z;end
   default: adder<=0;
  endcase
  // 3,4: first product and pipeline balancing
  p<=m*n;factor<=t;extra<=u;relay<=adder;
  preg<=p;relay2<=relay;
  m2<=op3==6?factor:op3==5?($signed(p)>>>8):($signed(p)>>>16);
  n2<=op3==6?extra:factor;
  // 5
  q<=m2*n2;rpass<=preg;
  acc<=op4==6?preg:op4==4?preg+64'sd2097152:op4==9?($signed(preg)>>>16)+relay2:relay2;
  // 6
  qreg<=q;addq<=acc;rpass2<=rpass;
  // 7
  reduction<=rpass2;
  case(op6)
   2,12,13:y<=qreg>>>16;
   4:y<=addq>>>22;
   5:y<=(qreg>>>24)+addq;
   6:y<=(qreg+addq)>>>16;
   default:y<=addq[31:0];
  endcase
 end
endmodule

// Unsigned restoring square root then division, once per vector.
module scalar0(input wire clk,start,input wire norm,input wire [63:0] ss,
 input wire [31:0] peak,output logic ready,output logic [31:0] result,step);
 logic [1:0] st=0;
 logic [5:0] count;
 logic [63:0] num,quot;
 logic [34:0] remn;
 logic [31:0] root,den;
 wire [34:0] testval=(st==1)?{remn[32:0],num[63:62]}:{remn[33:0],num[63]};
 wire [34:0] trial=(st==1)?{1'b0,root,2'b01}:{3'b0,den};
 wire ge=testval>=trial;
 always_ff @(posedge clk) begin
  ready<=0;
  if(start) begin
   remn<=0;root<=0;quot<=0;
   st<=norm?1:2;count<=norm?31:63;
   num<=norm?ss:64'd136365211648;den<=peak<64?64:peak;
  end else if(st!=0) begin
   count<=count-1'b1;remn<=ge?testval-trial:testval;
   num<=st==1?num<<2:num<<1;
   quot<={quot[62:0],ge};
   if(st==1) begin
    root<={root[30:0],ge};
    if(count==0) begin
     st<=2;num<=64'd128562368872;den<={root[30:0],ge};count<=63;remn<=0;quot<=0;
    end
   end else if(count==0) begin
    if(st==2) result<={quot[30:0],ge};
    if(st==2 && !norm) begin
     num<={24'b0,peak,8'b0};den<=127;count<=63;remn<=0;quot<=0;st<=3;
    end else begin
     if(st==3) step<={quot[30:0],ge};
     ready<=1;st<=0;
    end
   end
  end
 end
endmodule

