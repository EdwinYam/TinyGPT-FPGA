module bench #(parameter integer N=1)(input CLOCK_50,output DRAM_CLK,DRAM_CKE,DRAM_LDQM,DRAM_UDQM,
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
wire [9:0] len=512;
wire writing=phase==0;
wire [8:0] col=tick[8:0]-9'd3;
wire [15:0] pattern={page[6:0],col} ^ {page[12:7],page[9:0]} ^ 16'h59af;
logic [4:0] valid=0;
logic [15:0] expected[0:4];
wire issue=tick>=3 && tick<len+3;
// Source [127:0] four tokens x four K bytes, [134:128] word address,
// [135] load toggle, [136] start toggle, [138:137] shape.
wire [143:0] controls;
logic [1:0] shape=0;
wire [12:0] final_page=shape==0 ? 15 : 43;
wire [6:0] final_k=shape==2 ? 87 : 31;
wire [31:0] word_limit=shape==0 ? 2048 : 5632;
wire toggle=controls[136];

localparam logic [3:0] TOKEN_COUNT=N;
logic meta=0,sync=0,ack=0;
logic [47:0] pack_data=0;
logic [1:0] subword=0;
wire push=valid[4] && subword==3;
wire full,empty;
logic overflow=0;
always_ff @(posedge clk) begin
 if(writing) overflow<=0;
 if(valid[4]) begin
  pack_data<={din,pack_data[47:16]};
  subword<=subword+1'b1;
  if(push && full) overflow<=1;
 end
end
// 100 MHz producer and 50 MHz consumer. One FIFO entry holds eight weights.
wire [63:0] q;
logic [2:0] run_sync=0;
wire run=run_sync[2];
logic [1:0] ready=0;
logic wr=0,rd=0,upper=0,done=0;
logic [8:0] wi=0,ri=0;
wire pop=run && !empty && !ready[wr] && !done;
dcfifo #(.lpm_width(64),.lpm_numwords(512),.lpm_widthu(9),.lpm_showahead("ON"),
 .intended_device_family("Cyclone V"),.use_eab("ON"),.rdsync_delaypipe(4),.wrsync_delaypipe(4),
 .overflow_checking("ON"),.underflow_checking("ON")) fifo(
 .wrclk(clk),.rdclk(CLOCK_50),.data({din,pack_data}),.wrreq(push && !full),.rdreq(pop),
 .q(q),.wrfull(full),.rdempty(empty),.aclr(1'b0));
logic [63:0] banks[0:1023];
logic [63:0] weights;
wire fire=run && ready[rd] && !done;
logic [31:0] elapsed=0,active=0,startup=0,stall=0,words=0;
logic [6:0] k=0;
logic [8:0] rows=0;
logic [5:0] finish=0;
logic [5:0] row_end=0;
logic [1:0] first=0;
logic hi=0,v1=0,v2=0;
wire [31:0] selected=hi ? weights[63:32] : weights[31:0];
logic signed [15:0] product[0:4*N-1];
logic signed [31:0] sums[0:4*N-1],pair_sum[0:2*N-1],dot[0:N-1];
logic [8*N-1:0] quant;
logic [56*N-1:0] partial=0;
logic [64*N-1:0] output_data;
wire [255:0] padded=256'(output_data);
logic [2:0] load_sync=0;
logic [143:0] host1,host2;
logic [32*N-1:0] act;
(* ramstyle="M10K" *) logic [32*N-1:0] activations[0:127];
(* ramstyle="M10K" *) logic [64*N-1:0] outputs[0:63];
// Q10 scale, round nearest with ties away from zero, saturate to INT8.
function automatic [7:0] requant(input logic signed [31:0] x);
 logic signed [31:0] scaled;
 begin
  scaled=(x+(x[31]?32'sd511:32'sd512)) >>> 10;
  if(scaled>127) requant=8'h7f;
  else if(scaled < -128) requant=8'h80;
  else requant=scaled[7:0];
 end
endfunction
always_ff @(posedge CLOCK_50) begin
 host1<=controls;host2<=host1;
 load_sync<={load_sync[1:0],host2[135]};
 if(load_sync[2]!=load_sync[1]) activations[host2[134:128]]<=host2[32*N-1:0];
 act<=activations[k];
 output_data<=outputs[host2[133:128]];
 if(row_end[5]) begin
  partial<={quant,partial[56*N-1:8*N]};
  if(rows[2:0]==7) outputs[rows[8:3]]<={quant,partial};
 end
end
always_ff @(posedge CLOCK_50) begin
 run_sync<={run_sync[1:0],phase!=0};
 if(pop) banks[{wr,wi}]<=q;
 weights<=banks[{rd,ri}];
 hi<=upper;
 v1<=fire;v2<=v1;
 first<={first[0],fire && k==0};
 row_end<={row_end[4:0],fire && k==final_k};
 finish<={finish[4:0],fire && upper && words==word_limit-1};
 if(!run) begin k<=0;rows<=0;end
 else begin
  if(fire) k<=k==final_k ? 0 : k+1'b1;
  if(row_end[5]) rows<=rows+1'b1;
 end
 for(integer t=0;t<N;t++) begin
  for(integer j=0;j<4;j++) begin
   product[4*t+j]<=$signed(selected[j*8+:8]) * $signed(act[t*32+j*8+:8]);
   if(v2) sums[4*t+j]<=(first[1]?32'sd0:sums[4*t+j])+32'($signed(product[4*t+j]));
  end
  pair_sum[2*t]<=sums[4*t]+sums[4*t+1];
  pair_sum[2*t+1]<=sums[4*t+2]+sums[4*t+3];
  dot[t]<=pair_sum[2*t]+pair_sum[2*t+1];
  quant[t*8+:8]<=requant(dot[t]);
 end
 if(!run) begin
  ready<=0;wr<=0;rd<=0;upper<=0;wi<=0;ri<=0;done<=0;
  elapsed<=0;active<=0;startup<=0;stall<=0;words<=0;
 end else if(!done) begin
  elapsed<=elapsed+1'b1;
  if(pop) begin
   wi<=wi+1'b1;
   if(wi==511) begin ready[wr]<=1;wr<=!wr;end
  end
  if(fire) begin
   active<=active+1'b1;
   if(upper) begin
    upper<=0;ri<=ri+1'b1;words<=words+1'b1;
    if(ri==511) begin ready[rd]<=0;rd<=!rd;end
   end else upper<=1;
  end else if(words<word_limit) begin
   if(active==0) startup<=startup+1'b1;
   else stall<=stall+1'b1;
  end
  if(finish[5]) done<=1;
 end
end
altsource_probe #(.probe_width(504),.source_width(144),.instance_id("SDRM"),
.enable_metastability("NO"),.sld_auto_instance_index("YES"),.source_initial_value("0"))
dbg(.probe({8'hca,TOKEN_COUNT,shape,3'b0,overflow,done,ack,phase,errors,checked,elapsed,active,startup,stall,words,padded}),
.source(controls),.source_clk(clk),.source_ena(1'b1));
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
   shape<=controls[138:137];phase<=0;ack<=sync;cycles<=0;checked<=0;errors<=0;tick<=0;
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
   page<=page+1'b1;
   if(page==final_page) begin page<=0;phase<=writing?1:6;end
  end
 end
end
endmodule




