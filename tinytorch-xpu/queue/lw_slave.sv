// AXI3 device register aperture. One outstanding request, aligned 32-bit MMIO.
// Accept address first. Unsupported bursts are drained with SLVERR.
module lw_slave(input wire clk,rst,
 input wire [11:0] awid,wid,arid,input wire [20:0] awaddr,araddr,
 input wire [3:0] awlen,arlen,wstrb,input wire [2:0] awsize,arsize,
 input wire awvalid,wvalid,wlast,bready,arvalid,rready,input wire [31:0] wdata,
 output wire awready,wready,arready,bvalid,rvalid,rlast,
 output wire [11:0] bid,rid,output wire [1:0] bresp,rresp,output wire [31:0] rdata);
 localparam IDLE=0,WRITE=1,RESP=2,READ=3,SEND=4;
 logic [2:0] state;
 logic [11:0] tag;
 logic [20:0] addr;
 logic [3:0] remain;
 logic bad;
 logic [31:0] saved;
 wire [31:0] q;
 wire rv;
 assign awready=!rst && state==IDLE;
 assign arready=awready && !awvalid;
 assign wready=state==WRITE;
 assign bvalid=state==RESP;
 assign rvalid=state==SEND;
 assign rlast=remain==0;
 assign bid=tag;
 assign rid=tag;
 assign bresp=bad?2'b10:0;
 assign rresp=bresp;
 assign rdata=bad?0:rv?q:saved;
 wire invalid=bad || wstrb!=15 || wid!=tag || !wlast;
 queue_device device(clk,rst,{11'd0,addr},wdata,wready && wvalid && !invalid,
                     state==READ && !bad,rv,q);
 always_ff @(posedge clk)begin
  if(rst)state<=IDLE;
  else case(state)
   IDLE:if(awvalid)begin
    tag<=awid;addr<=awaddr;state<=WRITE;
    bad<=awlen!=0 || awsize!=2 || |awaddr[1:0] || |awaddr[20:19];
   end else if(arvalid)begin
    tag<=arid;addr<=araddr;state<=READ;remain<=arlen;
    bad<=arlen!=0 || arsize!=2 || |araddr[1:0] || |araddr[20:19];
   end
   WRITE:if(wvalid)begin
    bad<=invalid;
    if(wlast)state<=RESP;
   end
   RESP:if(bready)state<=IDLE;
   READ:state<=SEND;
   SEND:if(rready)begin
    if(remain==0)state<=IDLE;
    else remain<=remain-1'b1;
   end
   default:state<=IDLE;
  endcase
  if(rv)saved<=q;
 end
endmodule
