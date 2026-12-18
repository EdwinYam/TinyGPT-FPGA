module bench(input CLOCK_50,output DRAM_CLK,DRAM_CKE,DRAM_LDQM,DRAM_UDQM,
 output DRAM_CS_N,DRAM_RAS_N,DRAM_CAS_N,DRAM_WE_N,
 output logic [12:0] DRAM_ADDR,output logic [1:0] DRAM_BA,inout wire [15:0] DRAM_DQ);
wire [4:0] clocks;
wire locked;
altpll #(.operation_mode("NORMAL"),.inclk0_input_frequency(20000),
 .intended_device_family("Cyclone V"),.clk0_multiply_by(2),.clk0_divide_by(1),
 .clk1_multiply_by(2),.clk1_divide_by(1),.clk1_phase_shift("6000"),
 .port_locked("PORT_USED"),.width_clock(5)) pll(.inclk({1'b0,CLOCK_50}),.clk(clocks),.locked(locked),.areset(1'b0));
wire clk=clocks[0];
assign DRAM_CLK=clocks[1];
assign DRAM_CKE=1;
assign DRAM_LDQM=0;
assign DRAM_UDQM=0;
logic [3:0] cmd=7;
assign {DRAM_CS_N,DRAM_RAS_N,DRAM_CAS_N,DRAM_WE_N}=cmd;
logic oe=0;
logic [15:0] dout,din;
assign DRAM_DQ=oe?dout:16'bz;
always_ff @(posedge clk) din<=DRAM_DQ;
logic [15:0] init_count=0;
logic [12:0] page=0;
logic [9:0] tick=0;
logic [3:0] phase=0;
logic [31:0] cycles=0,errors=0,checked=0;
logic [31:0] results[0:4];
wire [9:0] len=phase==2?64:phase==3?16:phase>=4?64:512;
wire writing=phase==0 || phase==4;
wire [8:0] col=tick[8:0]-9'd3;
wire [15:0] pattern={page[6:0],col} ^ {page[12:7],page[9:0]} ^ 16'h59af;
logic [4:0] valid=0;
logic [15:0] expected[0:4];
wire issue=tick>=3 && tick<len+3;
logic [127:0] trace=0;
always_ff @(posedge clk) if(page==0 && phase==1 && tick>=7 && tick<=14)
 trace<={trace[111:0],din};
wire toggle;
logic meta=0,sync=0,ack=0;
altsource_probe #(.probe_width(384),.source_width(1),.instance_id("SDRM"),
.enable_metastability("NO"),.sld_auto_instance_index("YES"),.source_initial_value("0"))
dbg(.probe({trace,16'hbeef,11'b0,ack,phase,errors,checked,results[0],results[1],results[2],results[3],results[4]}),
.source(toggle),.source_clk(clk),.source_ena(1'b1));
always_ff @(posedge clk) begin
 meta<=toggle; sync<=meta;
 cmd<=7; oe<=0; DRAM_ADDR<=0; DRAM_BA<=page[1:0];
 valid<={valid[3:0],1'b0};
 expected[0]<=pattern;
 for(integer i=1;i<5;i++) expected[i]<=expected[i-1];
 if(valid[4]) begin
  checked<=checked+1;
  if(din!=expected[4]) errors<=errors+1;
 end
 if(!locked) init_count<=0;
 else if(init_count<22000) begin
  init_count<=init_count+1'b1;
  case(init_count)
   21000:begin cmd<=2;DRAM_ADDR<=1024;end
   21020,21040,21060,21080,21100,21120,21140,21160:cmd<=1;
   21200:begin cmd<=0;DRAM_ADDR<=13'h030;end
  endcase
 end else if(phase==6) begin
  tick<=tick==511?0:tick+1'b1;
  if(tick==0) cmd<=1;
  if(tick==30 && sync!=ack) begin
   phase<=0;ack<=sync;cycles<=0;checked<=0;errors<=0;tick<=0;
  end
 end else begin
  cycles<=cycles+1'b1;
  tick<=tick+1'b1;
  if(tick==0) begin cmd<=3;DRAM_ADDR<={2'b0,page[12:2]};end
  if(issue) begin
   cmd<=writing?4:5; DRAM_ADDR<={4'b0,col};oe<=writing;dout<=pattern;
   valid[0]<=!writing;
  end
  if(tick==len+8) begin cmd<=2;DRAM_ADDR<=1024;end
  if(tick==len+11) cmd<=1;
  if(tick==len+21) begin
   tick<=0;
   if(phase==4) phase<=5;
   else begin
    page<=page+1'b1;
    if(phase==5) phase<=4;
    if(page==8191) begin
     results[phase==5?4:phase]<=cycles+1'b1;
     cycles<=0;phase<=phase+1'b1;
    end
   end
  end
 end
end
endmodule


