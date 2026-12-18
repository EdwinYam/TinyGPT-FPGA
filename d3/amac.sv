// 128 signed INT4 x INT8 multipliers, balanced registered reduction.
// Each pair of 256-bit DDR beats feeds one vector. Valid gaps are legal.
module mac128(input wire clk,rst,valid,last,input wire [511:0] w,
 input wire signed [31:0] scale,input wire [1023:0] x,output logic signed [31:0] result,output logic done);
 logic signed [11:0] mul[0:127];
 logic signed [19:0] tree[0:6][0:63];
 logic [7:0] v,e;
 
 logic signed [55:0] acc;
 logic signed [31:0] sc[0:7];
 logic signed [51:0] prod,prod2;
 logic pv,pe,pv2,pe2;
 integer k;
 always_ff @(posedge clk) begin
  sc[0]<=scale;
  for(k=1;k<8;k=k+1)sc[k]<=sc[k-1];
  prod<=tree[6][0]*sc[7];prod2<=prod;
  pv<=!rst&&v[7];pe<=e[7];pv2<=!rst&&pv;pe2<=pe;
 end
 genvar i,j;
 generate
 for(i=0;i<128;i=i+1) begin:lane
  always_ff @(posedge clk) mul[i]<=$signed(w[4*i+:4])*$signed(x[8*i+:8]);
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
  if(rst) begin v<=0;e<=0;acc<=0;done<=0;result<=0;end
  else begin
   v<={v[6:0],valid};e<={e[6:0],last};done<=pv2&&pe2;
   if(pv2) begin
    if(pe2) begin result<=(acc+prod2)>>>8;acc<=0;end
    else acc<=acc+prod2;
   end
  end
 end
endmodule
