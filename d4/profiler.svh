// D4 v1. 32-bit counts per host command. Sample only after IDLE + 2 clocks.
// Register event enables to isolate the decoder from counter carry chains.
wire prof_start = state==IDLE && wr && addr==0 && wd[17:0]<151936 && (!wd[31] || position<127);
wire active_token = state!=IDLE && state!=RESTART;
wire block_pc = (pc>=2 && pc<=39) || (pc>=49 && pc<=54);
wire matrix_phase = state==MAT || state==TAIL;
wire [63:0] events;
assign events[0] = 0;
assign events[1] = active_token;
assign events[2] = state==DECODE && op==255;
assign events[3] = dv;
assign events[4] = writing && !stall;
assign events[5] = reading && !stall;
assign events[6] = reading && stall;
assign events[7] = writing && stall;
assign events[8] = matrix_phase;
assign events[9] = matrix_phase && dv;
assign events[10] = matrix_phase && !dv && got<limit;
assign events[11] = fire;
assign events[12] = state==ATT;
assign events[13] = state==ATT && dv;
assign events[14] = state==ATT && attmac;
assign events[15] = state==ATT && attread;
assign events[16] = state==LOAD;
assign events[17] = state==LOAD && dv;
assign events[18] = state==STREAM;
assign events[19] = state==WAITDIV;
assign events[20] = active_token && pc<2;
assign events[21] = active_token && block_pc && (pc<=27 || pc==54);
assign events[22] = active_token && block_pc && pc>27 && pc!=54;
assign events[23] = active_token && !block_pc && pc>=2 && pc!=46 && pc!=47;
assign events[24] = active_token && (pc==46 || pc==47);
assign events[25] = matrix_phase && dv && pc==46;
assign events[26] = matrix_phase && dv && (pc==32 || pc==33 || pc==37);
assign events[27] = matrix_phase && dv && pc!=46 && pc!=32 && pc!=33 && pc!=37;
assign events[28] = state==RESTART;
assign events[29] = state==TAIL;
assign events[30] = matrix_phase && !dv && issued>got;
assign events[31] = matrix_phase && dv && beat==0 && (!padded || got<limit-8);
assign events[32] = matrix_phase && pc==32;
assign events[33] = matrix_phase && pc==33;
assign events[34] = matrix_phase && pc==37;
assign events[35] = matrix_phase && pc==7;
assign events[36] = matrix_phase && pc==8;
assign events[37] = matrix_phase && pc==9;
assign events[38] = matrix_phase && pc==26;
assign events[39] = state==ATT && attread && !dv;
logic [63:0] sampled;
logic clear_prof;
always_ff @(posedge clk) begin
 sampled<=events;
 clear_prof<=rst || prof_start;
end
assign prof_count[0]=32'h44340001;
genvar n;
generate
 for(n=1;n<64;n=n+1) begin: counters
  if(n>=40) assign events[n]=active_token && block_pc && layer==n-40;
  always_ff @(posedge clk)
   if(clear_prof) prof_count[n]<=0;
   else if(sampled[n]) prof_count[n]<=prof_count[n]+1'b1;
 end
endgenerate

