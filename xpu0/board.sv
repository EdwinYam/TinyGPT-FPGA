module board(input wire CLOCK_50);
 logic [7:0] boot=0;
 always_ff @(posedge CLOCK_50)boot<={boot[6:0],1'b1};
 wire [31:0] addr,wd,data;
 wire rd,wr,rv;
 wire [3:0] be;
 bridge b(.clk_clk(CLOCK_50),.clk_reset_reset(!boot[7]),.master_address(addr),
  .master_read(rd),.master_write(wr),.master_writedata(wd),.master_byteenable(be),
  .master_waitrequest(1'b0),.master_readdatavalid(rv),
  .master_readdata(data),.master_reset_reset());
 xpu device(CLOCK_50,!boot[7],addr,wd,wr,rd,rv,data);
endmodule
