// Single-entry dependent vector queue. Each credit is one committed B-bank
// element (linear order row0:A,row0:B,...). No same-clock RAW bypass.
module async_queue(input wire clk,reset,launch,enable,produce,reserved,
 input wire [12:0] rows,output logic active,
 output wire issue,output wire [13:0] rd_index,wr_index,
 output wire take_a,take_op,scale_out,store,joined,waiting);
 logic [13:0] produced,issued,retired,limit;
 logic [10:0] valid;
 assign waiting=active && produced!=issued;
 assign issue=waiting && !reserved;
 assign rd_index=issued;
 assign wr_index=retired;
 assign take_a=valid[0];
 assign take_op=valid[1];
 assign scale_out=valid[9];
 assign store=valid[10];
 assign joined=active && store && retired==limit-1'b1;
 always_ff @(posedge clk)begin
  if(reset || launch)begin
   produced<=0;issued<=0;retired<=0;valid<=0;limit<={rows,1'b0};
   active<=!reset && enable;
  end else begin
   valid<={valid[9:0],issue};
   if(active && produce)produced<=produced+1'b1;
   if(issue)issued<=issued+1'b1;
   if(store)retired<=retired+1'b1;
   if(joined)active<=0;
  end
 end
endmodule
