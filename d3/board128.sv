module board(input wire CLOCK_50);wire clk,locked;
altera_pll #(.reference_clock_frequency("50.0 MHz"),.operation_mode("direct"),
.number_of_clocks(1),.output_clock_frequency0("110.000000 MHz"),.pll_type("General"))
pll(.refclk(CLOCK_50),.rst(1'b0),.outclk(clk),.locked(locked),.fbclk(1'b0));
logic [7:0] boot=0;
always_ff @(posedge clk) boot<={boot[6:0],locked};
wire [31:0] addr,wd;
wire rd,wr;
wire [3:0] be;
wire rv,stall,reading,dv;
wire [31:0] hostdata;
wire [26:0] ramaddr;
wire [255:0] data,kvdata;wire writing;wire [7:0] burst;
bridge b(.clk_clk(clk),.clk_reset_reset(!boot[7]),.master_address(addr),
.master_read(rd),.master_write(wr),.master_writedata(wd),.master_byteenable(be),
.master_waitrequest(1'b0),.master_readdatavalid(rv),
.master_readdata(hostdata),.master_reset_reset());
decoder24 core(clk,!boot[7],addr,wd,wr,rd,rv,hostdata,ramaddr,reading,stall,dv,data,writing,kvdata,burst);
memsys_ARM_A9_HPS_fpga_interfaces m(.f2h_stm_hwevents(28'd0),.f2h_sdram0_clk(clk),
.f2h_sdram0_ADDRESS(ramaddr),.f2h_sdram0_BURSTCOUNT(burst),
.f2h_sdram0_READ(reading),.f2h_sdram0_WRITE(writing),.f2h_sdram0_WRITEDATA(kvdata),
.f2h_sdram0_BYTEENABLE(32'hffffffff),.f2h_sdram0_READDATA(data),
.f2h_sdram0_READDATAVALID(dv),.f2h_sdram0_WAITREQUEST(stall));
endmodule




