module local_sram #(parameter AW=13)(input wire clk,input wire [AW-1:0] ra,wa,
 input wire we,input wire [15:0] d,output wire [15:0] q);
`ifdef FPGA_M10K
 altsyncram #(.operation_mode("DUAL_PORT"),.intended_device_family("Cyclone V"),
 .ram_block_type("M10K"),.width_a(16),.width_b(16),.widthad_a(AW),.widthad_b(AW),
 .numwords_a(1<<AW),.numwords_b(1<<AW),.width_byteena_a(1),
 .address_reg_b("CLOCK0"),.outdata_reg_b("UNREGISTERED"),
 .read_during_write_mode_mixed_ports("OLD_DATA")) mem(
 .clock0(clk),.address_a(wa),.address_b(ra),.wren_a(we),.data_a(d),.q_b(q),
 .rden_b(1'b1),.clocken0(1'b1),.clocken1(1'b1),.byteena_a(1'b1),
 .aclr0(1'b0),.aclr1(1'b0),.addressstall_a(1'b0),.addressstall_b(1'b0));
`else
 logic [15:0] mem[0:(1<<AW)-1],r;
 always_ff @(posedge clk)begin
  r<=mem[ra];
  if(we)mem[wa]<=d;
 end
 assign q=r;
`endif
endmodule
