`timescale 1ns/1ps
// Start just after V at position 1. Equal scores and opposite V values
// make a missing bank selector visible on every attention writeback.
module test_attention;
 logic clk=0,rst=1,dv=0;
 wire rd,wr;
 wire [26:0] address;
 wire [255:0] wd;
 wire [7:0] burst;
 wire [31:0] hostdata;
 wire rv;
 decoder24 dut(clk,rst,32'd0,32'd0,1'b0,1'b0,rv,hostdata,address,rd,
    1'b0,dv,256'd0,wr,wd,burst);
 always #5 clk=!clk;
 integer i,pending=0,writes=0,reads=0,outputs=0;
 always @(posedge clk) if(!rst)begin
  if(wr)begin
   if(address!==(writes<32?27'h680020:27'h698020)+(writes%32)) $fatal(1,"KV write bank");
   writes=writes+1;
  end
  if(rd)begin
   if(address!==(reads<2?27'h680000:27'h698000)+16*(reads%2)) $fatal(1,"KV read bank");
   pending=pending+16; reads=reads+1;
  end
  dv<=0;
  if(pending>0 && $urandom_range(3,0)!=0)begin dv<=1;pending=pending-1;end
  if(dut.av)begin
   if(dut.writer!==(outputs>=896))$fatal(1,"cross-lane write %d",outputs);
   outputs=outputs+1;
  end
 end
 initial begin
  repeat(6)@(negedge clk);
  for(i=0;i<2048;i=i+1)dut.causal.raw[i]=0;
  for(i=0;i<256;i=i+1)dut.causal.vv[i]=(i<128)?4096:-4096;
  rst=0;
  dut.pc=9;dut.position=1;dut.cmd=dut.code[9];dut.state=7;
  repeat(12000)begin
   @(negedge clk);
   if(outputs==1792)begin
    if(reads!=4 || writes!=64)$fatal(1,"KV traffic");
    for(i=0;i<896;i=i+1)begin
     if(($signed(dut.scratchA[5120+i])>0)!==1'b1 ||
        ($signed(dut.scratchA[13312+i])<0)!==1'b1)$fatal(1,"mixed bank %d",i);
    end
    $display("PASS position 1, 1792 isolated attention writes and disjoint KV banks");
    $finish;
   end
  end
  $fatal(1,"timeout");
 end
endmodule
