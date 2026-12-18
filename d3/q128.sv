module board(input wire CLOCK_50);wire clk,locked;
altera_pll #(.reference_clock_frequency("50.0 MHz"),.operation_mode("direct"),
.number_of_clocks(1),.output_clock_frequency0("100.000000 MHz"),.pll_type("General"))
pll(.refclk(CLOCK_50),.rst(1'b0),.outclk(clk),.locked(locked),.fbclk(1'b0));
logic [7:0] boot=0;
always_ff @(posedge clk) boot<={boot[6:0],locked};
wire [31:0] addr,wd;
wire rd,wr;
wire [3:0] be;
logic rv,sel;
logic [31:0] status,memdata;
wire hostwait; bridge b(.clk_clk(clk),.clk_reset_reset(!boot[7]),.master_address(addr),
.master_read(rd),.master_write(wr),.master_writedata(wd),.master_byteenable(be),
.master_waitrequest(hostwait),.master_readdatavalid(rv),
.master_readdata(sel?memdata:status),.master_reset_reset());
// Control: base and length in 32-byte words, then start. All jobs are
// multiples of 16 beats. Writes are packed in order into one DDR beat.
logic [24:0] base,limit,issued,got,wrptr;
logic [5:0] last_group,group_idx;
logic [8:0] finalpipe;
logic busy,pending,half,fire,eor;
logic [2:0] subword;
logic [255:0] packdata,lo;
logic [511:0] vec;
logic [1023:0] act;
logic [31:0] cycles,rows,checksum,macgroups;
wire stall,dv;
wire [255:0] data;
wire start=wr && addr==0 && !busy && !pending;
wire reading=busy && issued<limit && (issued-got)<256;
wire [24:0] wordaddr=25'h0800000+(pending ? wrptr : (base+issued));
assign hostwait=pending || (busy && wr);
wire signed [31:0] dot;
wire done;
logic [31:0] results[0:16383];
// Programmable 38 x 128 activation bytes; JTAG writes 32 bits at a time.
genvar bank;
generate for(bank=0;bank<32;bank=bank+1) begin:inputs
 (* ramstyle="M10K" *) logic [31:0] vectors[0:63];
 always_ff @(posedge clk) begin
  if(wr && !hostwait && addr[31:16]==16'h0002 && addr[6:2]==bank)
   vectors[addr[12:7]]<=wd;
  act[bank*32+:32]<=vectors[group_idx];
 end
end endgenerate
mac128 u(clk,!boot[7]||start,fire,eor,vec,act,dot,done);
always_ff @(posedge clk) begin
 if(done) results[rows[13:0]]<=dot;
 memdata<=results[addr[15:2]];
 rv<=rd;sel<=addr[16];
 case(addr[5:2])
 0:status<=32'h4d414331;
 1:status<=busy;
 2:status<=cycles;
 3:status<=rows;
 4:status<=got;
 5:status<=wrptr;
 6:status<=checksum;
 7:status<=macgroups;
 8:status<=issued;
 9:status<=subword;
 default:status<=0;
 endcase
 if(!boot[7]) begin
  busy<=0;pending<=0;wrptr<=0;subword<=0;fire<=0;group_idx<=0;
  rows<=0;cycles<=0;checksum<=0;issued<=0;got<=0;macgroups<=0;half<=0;
 end else begin
  fire<=0;
  if(pending && !stall) begin pending<=0;wrptr<=wrptr+1'b1;end
  if(wr && !hostwait) begin
   case(addr)
    4:base<=wd[24:0];
    8:limit<=wd[24:0];
    12:last_group<=wd[5:0];
    16:begin wrptr<=wd[24:0];subword<=0;checksum<=0;end
    default:if(addr[31:28]==4'h2 && (&be)) begin
     packdata[subword*32+:32]<=wd;subword<=subword+1'b1;
     checksum<=checksum+wd;
     if(subword==7) pending<=1;
    end
   endcase
  end
  if(start) begin
   busy<=1;issued<=0;got<=0;rows<=0;cycles<=0;half<=0;group_idx<=0;macgroups<=0;
  end else if(busy) begin
   cycles<=cycles+1;
   if(reading && !stall) issued<=issued+16;
   if(dv) begin
    got<=got+1'b1;half<=!half;
    if(!half) lo<=data;
    else begin
     vec<={data,lo};fire<=1;eor<=group_idx==last_group;
     group_idx<=group_idx==last_group ? 0 : group_idx+1'b1;
     macgroups<=macgroups+1'b1;
    end
   end
   if(done) begin
    rows<=rows+1'b1;
    if(got==limit && !fire && group_idx==0 && finalpipe[8]) busy<=0;
   end
  end
 end
end

always_ff @(posedge clk)
 if(start || !boot[7]) finalpipe<=0;
 else finalpipe<={finalpipe[7:0],fire && got==limit};
memsys_ARM_A9_HPS_fpga_interfaces m(.f2h_stm_hwevents(28'd0),.f2h_sdram0_clk(clk),
.f2h_sdram0_ADDRESS({2'b00,wordaddr}),.f2h_sdram0_BURSTCOUNT(pending?8'd1:8'd16),
.f2h_sdram0_READ(reading),.f2h_sdram0_WRITE(pending),.f2h_sdram0_WRITEDATA(packdata),
.f2h_sdram0_BYTEENABLE(32'hffffffff),.f2h_sdram0_READDATA(data),
.f2h_sdram0_READDATAVALID(dv),.f2h_sdram0_WAITREQUEST(stall));
endmodule


