// Avalon-MM host, byte addressing. 512-byte aligned region, 16 beats/burst.
// Start only after calibration. Reset only when all prior reads drained.
module ddr_probe #(parameter integer BURSTS=524288)(
 input wire clk,rst,start, input wire [31:0] base,
 output logic [31:0] address, output wire [4:0] burstcount,
 output wire read, input wire waitrequest,readdatavalid,
 input wire [255:0] readdata,
 output logic busy,done, output logic [31:0] cycles,beats,
 output logic [255:0] checksum);
 logic [31:0] issued;
 assign burstcount=16;
 assign read=busy && issued<BURSTS && ((issued<<4)-beats < 128);
 always_ff @(posedge clk) begin
   if(rst || (start && !busy)) begin
     busy<=!rst; done<=0; address<=base; cycles<=0;
     beats<=0; issued<=0; checksum<=0;
   end else if(busy) begin
     cycles<=cycles+1;
     if(read && !waitrequest) begin
       issued<=issued+1; address<=address+512;
     end
     if(readdatavalid) begin
       beats<=beats+1; checksum<=checksum^readdata;
       if(beats==BURSTS*16-1) begin busy<=0; done<=1; end
     end
   end
 end
endmodule
