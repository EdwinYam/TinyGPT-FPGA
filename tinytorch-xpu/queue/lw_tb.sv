module lw_tb;
 logic clk=0,rst=1;
 always #5 clk=!clk;
 logic [11:0] awid=8,wid=8,arid=17;
 logic [20:0] awaddr='h8000,araddr='h8000;
 logic [3:0] awlen=0,arlen=0,wstrb=15;
 logic [2:0] awsize=2,arsize=2;
 logic awvalid=0,wvalid=0,wlast=1,bready=0,arvalid=0,rready=0;
 logic [31:0] wdata=54321;
 wire [11:0] bid,rid;
 wire awready,wready,arready,bvalid,rvalid,rlast;
 wire [1:0] bresp,rresp;
 wire [31:0] rdata;
 lw_slave dut(.*);
 initial begin
  repeat(5)@(negedge clk);rst=0;wvalid=1;
  repeat(2)@(negedge clk);if(wready)$fatal(1,"early W");
  awvalid=1;@(negedge clk);awvalid=0;
  if(!wready)$fatal(1,"no W");
  @(negedge clk);wvalid=0;
  repeat(3)@(negedge clk);
  if(!bvalid || bresp!==0 || bid!==8)$fatal(1,"B");
  bready=1;@(negedge clk);arvalid=1;
  @(negedge clk);arvalid=0;
  repeat(5)begin
   @(negedge clk);
   if(!rvalid || rdata!==54321 || rid!==17 || !rlast || rresp!==0)$fatal(1,"R");
  end
  rready=1;@(negedge clk);arvalid=1;arlen=1;
  @(negedge clk);arvalid=0;
  @(negedge clk);if(!rvalid || rresp!==2 || rlast)$fatal(1,"burst");
  @(negedge clk);if(!rlast || !rvalid || rresp!==2)$fatal(1,"burst end");
  $display("PASS AXI3");$finish;
 end
endmodule
