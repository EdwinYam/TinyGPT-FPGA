// 112 accepted beats per row. Lane 0 occupies the least significant bits.
module qdot(input logic clk, rst, valid,
 input logic [31:0] weights, input logic [63:0] activations,
 output logic signed [31:0] result, output logic done);
 logic [6:0] beat;
 logic signed [31:0] acc, partial;
 logic signed [11:0] prod [0:7];
 genvar i; generate for(i=0;i<8;i=i+1) begin : lanes
   always_ff @(posedge clk) prod[i]<=$signed(weights[4*i+:4])*$signed(activations[8*i+:8]);
 end
 endgenerate
 logic [2:0] v;
 logic signed [13:0] pair_sum[0:3];
 always_ff @(posedge clk) begin
   v<=rst ? 3'b0 : {v[1:0],valid};
   for(int j=0;j<4;j++) pair_sum[j]<=prod[2*j]+prod[2*j+1];
   partial<=(pair_sum[0]+pair_sum[1])+(pair_sum[2]+pair_sum[3]);
 end
 always_ff @(posedge clk) begin
   if(rst) begin
     acc<=0; beat<=0; done<=0; result<=0;
   end else begin
     done<=0;
     if(v[2]) begin
       if(beat==111) begin
         result<=acc+partial; done<=1; beat<=0; acc<=0;
       end else begin
         acc<=acc+partial; beat<=beat+1'b1;
       end
     end
   end
 end
endmodule


