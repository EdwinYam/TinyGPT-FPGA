`timescale 1ns/1ps
module tb128;
logic clk=0,rst=1,valid=0,last=0;
logic [511:0] w;
logic [1023:0] x;
wire signed [31:0] result;
wire done;
logic [31:0] rom[0:100351],gold[0:895];
mac128 dut(.*);
always #5 clk=~clk;
integer seen=0;
always @(negedge clk) if(done) begin
 if(result!==gold[seen]) $fatal(1,"row=%d actual=%d expected=%d",seen,result,gold[seen]);
 seen=seen+1;
end
initial begin
 $readmemh("../qwen_fpga/weights.hex",rom);
 $readmemh("../qwen_fpga/reference.hex",gold);
 repeat(3) @(negedge clk);
 rst=0;
 for(int b=0;b<6272;b++) begin
  if(b%17==0) begin valid=0; @(negedge clk);end
  valid=1;last=b%7==6;
  for(int i=0;i<16;i++)w[i*32+:32]=rom[b*16+i];
  for(int j=0;j<128;j++)x[j*8+:8]=((b%7)*128+j)*73+19-128;
  @(negedge clk);
 end
 valid=0;repeat(12) @(negedge clk);
 if(seen!=896)$fatal(1,"seen %d",seen);
 $display("PASS 128 lanes 896 rows"); $finish;
end
endmodule
