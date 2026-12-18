module board(input wire CLOCK_50);wire clk,locked;
altera_pll #(.reference_clock_frequency("50.0 MHz"),.operation_mode("direct"),
.number_of_clocks(1),.output_clock_frequency0("125.000000 MHz"),.pll_type("General"))
pll(.refclk(CLOCK_50),.rst(1'b0),.outclk(clk),.locked(locked),.fbclk(1'b0));
logic [7:0] boot=0;
always_ff @(posedge clk) boot<={boot[6:0],locked};
wire [31:0] addr,wd;
wire rd,wr;
wire [3:0] be;
logic rv,sel;
logic [31:0] status,memdata;
bridge b(.clk_clk(clk),.clk_reset_reset(!boot[7]),.master_address(addr),
.master_read(rd),.master_write(wr),.master_writedata(wd),.master_byteenable(be),
.master_waitrequest(1'b0),.master_readdatavalid(rv),
.master_readdata(status),.master_reset_reset());
wire [255:0] data;
wire stall,dv;
logic [24:0] pos,received;
logic [31:0] elapsed,wtime,rtime,errors;
logic [1:0] state;
logic [23:0] limit;
wire writing=state==1;
wire reading=state==2 && pos<limit && (pos-received)<512;
wire [24:0] wordaddr=25'h0800000+pos;
function automatic [255:0] pattern(input [24:0] p);
 integer i;
 begin
 for(i=0;i<8;i=i+1) pattern[i*32+:32]={4'hA,p,i[2:0]}^(32'h13579bdf*i);
 end
endfunction
wire [255:0] payload=pattern(pos);
logic [7:0] mismatch;
wire [255:0] expected=pattern(received);
always_ff @(posedge clk) begin
 rv<=rd;
 case(addr[4:2])
 0:status<=32'h44445233;
 1:status<=state;
 2:status<=wtime;
 3:status<=rtime;
 4:status<=errors;
 5:status<=pos;
 6:status<=received;
 7:status<=elapsed;
 endcase
 if(!boot[7] || (wr && addr==0 && state!=1 && state!=2)) begin
   state<=boot[7] ? 1:0;
   limit<=wd[0]?24'h800000:24'h008000;
   pos<=0;received<=0;errors<=0;elapsed<=0;wtime<=0;rtime<=0;mismatch<=0;
 end else begin
   mismatch<=0;
   if(|mismatch) errors<=errors+1;
   if(state==1 || state==2) elapsed<=elapsed+1;
   if(writing && !stall) begin
     pos<=pos+1;
     if(pos==limit-1) begin
       wtime<=elapsed+1; elapsed<=0;state<=2;pos<=0;
     end
   end
   if(reading && !stall) pos<=pos+64;
   if(state==2 && dv) begin
     received<=received+1;
     for(int k=0;k<8;k=k+1) mismatch[k]<=data[k*32+:32]!=expected[k*32+:32];
     if(received==limit-1) begin state<=3;rtime<=elapsed+1;end
   end
 end
end
memsys_ARM_A9_HPS_fpga_interfaces m(.f2h_stm_hwevents(28'd0),.f2h_sdram0_clk(clk),
.f2h_sdram0_ADDRESS({2'b00,wordaddr[24:6],6'b0}),.f2h_sdram0_BURSTCOUNT(8'd64),
.f2h_sdram0_READ(reading),.f2h_sdram0_WRITE(writing),.f2h_sdram0_WRITEDATA(payload),
.f2h_sdram0_BYTEENABLE(32'hffffffff),.f2h_sdram0_READDATA(data),
.f2h_sdram0_READDATAVALID(dv),.f2h_sdram0_WAITREQUEST(stall));
endmodule

