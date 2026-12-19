// 128 signed asymmetric W4 x INT16 multipliers, balanced registered reduction.
// Each pair of 256-bit DDR beats feeds one vector. Valid gaps are legal.
module mac128(input wire clk,rst,valid,last,input wire [511:0] w,
 input wire signed [31:0] scale,input wire [2047:0] x,output logic signed [31:0] result,output logic done,
 input wire attention,input wire [575:0] lhs,rhs,output wire [1151:0] products);
 wire signed [20:0] mul[0:127];
 logic signed [27:0] tree[0:6][0:63];
 logic [7:0] v,e;
 
 logic signed [63:0] acc,other;
 logic signed [31:0] sc[0:7];
 logic signed [59:0] prod,prod2;
 logic pv,pe,pv2,pe2;
 logic val0,last0;
 logic signed [31:0] sc0;
 integer k;
 always_ff @(posedge clk) begin
  val0<=valid&&!rst;last0<=last;sc0<={5'b0,scale[26:0]};sc[0]<=sc0;
  for(k=1;k<8;k=k+1)sc[k]<=sc[k-1];
  prod<=tree[6][0]*sc[7];prod2<=prod;
  pv<=!rst&&v[7];pe<=e[7];pv2<=!rst&&pv;pe2<=pe;
 end
 genvar i,j;
 generate
 for(i=0;i<128;i=i+1) begin:lane
  wire signed [4:0] centered=w[4*i+:4]-scale[31:27];
  if(i<32)begin:shared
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
  end
 end
 for(i=0;i<64;i=i+1) begin:first
  always_ff @(posedge clk) tree[0][i]<=mul[2*i]+mul[2*i+1];
 end
 for(j=1;j<7;j=j+1) begin:level
  for(i=0;i<(64>>j);i=i+1) begin:node
   always_ff @(posedge clk) tree[j][i]<=tree[j-1][2*i]+tree[j-1][2*i+1];
  end
 end
 endgenerate
 always_ff @(posedge clk) begin
  if(rst) begin v<=0;e<=0;acc<=0;other<=0;done<=0;result<=0;end
  else begin
   v<={v[6:0],val0};e<={e[6:0],last0};done<=pv2&&pe2;
   if(pv2) begin
    // Products retire strictly A,B. Rotate only on a valid product.
    acc<=other;
    if(pe2) begin result<=(acc+prod2)>>>16;other<=0;end
    else other<=acc+prod2;
   end
  end
 end
endmodule
