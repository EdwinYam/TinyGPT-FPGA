module hps_top(input wire CLOCK_50);
 wire clk=CLOCK_50;
 wire reset_n;
 logic [7:0] boot=0;
 always_ff @(posedge clk)boot<=reset_n?{boot[6:0],1'b1}:0;
 wire rst=!boot[7];
 wire [11:0] awid,wid,arid,bid,rid;
 wire [20:0] awaddr,araddr;
 wire [3:0] awlen,arlen,wstrb;
 wire [2:0] awsize,arsize;
 wire awvalid,wvalid,wlast,bready,arvalid,rready;
 wire awready,wready,arready,bvalid,rvalid,rlast;
 wire [1:0] bresp,rresp;
 wire [31:0] wdata,rdata;
 lw_slave bridge(.*);
 hps_queue_ARM_A9_HPS_fpga_interfaces fpga(
  .h2f_rst_n(reset_n),.f2h_stm_hwevents(28'd0),.h2f_lw_axi_clk(clk),
  .f2h_sdram0_clk(clk),.f2h_sdram0_READ(1'b0),.f2h_sdram0_WRITE(1'b0),
  .f2h_sdram0_WRITEDATA(256'd0),.f2h_sdram0_ADDRESS(27'd0),
  .f2h_sdram0_BYTEENABLE(32'd0),.f2h_sdram0_BURSTCOUNT(8'd1),
  .h2f_lw_AWID(awid),
  .h2f_lw_WID(wid),
  .h2f_lw_ARID(arid),
  .h2f_lw_AWADDR(awaddr),
  .h2f_lw_ARADDR(araddr),
  .h2f_lw_AWLEN(awlen),
  .h2f_lw_ARLEN(arlen),
  .h2f_lw_WSTRB(wstrb),
  .h2f_lw_AWSIZE(awsize),
  .h2f_lw_ARSIZE(arsize),
  .h2f_lw_AWVALID(awvalid),
  .h2f_lw_WVALID(wvalid),
  .h2f_lw_WLAST(wlast),
  .h2f_lw_BREADY(bready),
  .h2f_lw_ARVALID(arvalid),
  .h2f_lw_RREADY(rready),
  .h2f_lw_WDATA(wdata),
  .h2f_lw_AWREADY(awready),
  .h2f_lw_WREADY(wready),
  .h2f_lw_ARREADY(arready),
  .h2f_lw_BVALID(bvalid),
  .h2f_lw_RVALID(rvalid),
  .h2f_lw_RLAST(rlast),
  .h2f_lw_BID(bid),
  .h2f_lw_RID(rid),
  .h2f_lw_BRESP(bresp),
  .h2f_lw_RRESP(rresp),
  .h2f_lw_RDATA(rdata)
 );
endmodule
