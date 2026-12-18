module board(input wire CLOCK_50);
wire clk=CLOCK_50;
logic [7:0] boot=0;
always_ff @(posedge clk) boot<={boot[6:0],1'b1};
wire [31:0] addr,wd;
wire rd,wr;
wire [3:0] be;
logic rv,sel;
logic [31:0] status,memdata;
bridge b(.clk_clk(clk),.clk_reset_reset(!boot[7]),.master_address(addr),
.master_read(rd),.master_write(wr),.master_writedata(wd),.master_byteenable(be),
.master_waitrequest(1'b0),.master_readdatavalid(rv),
.master_readdata(sel?memdata:status),.master_reset_reset());
wire rst=!boot[7] || (wr && addr==0);
wire valid=wr && addr[31:20]==1 && (&be);
logic [31:0] words,rows,sum,ticks;
logic [6:0] beat;
logic [7:0] base_x;
wire [63:0] x;
genvar i; generate for(i=0;i<8;i=i+1) begin : lane_x assign x[8*i+:8]=base_x+73*i; end endgenerate
wire done;
wire signed [31:0] result;
qdot core(clk,rst,valid,wd,x,result,done);
logic [31:0] results[0:1023];
always_ff @(posedge clk) begin
 if(done) results[rows[9:0]]<=result;
 memdata<=results[addr[11:2]];
 sel<=addr[12]; rv<=rd;
 case(addr[4:2])
 0:status<=32'h5157454e;
 1:status<=words;
 2:status<=rows;
 3:status<=sum;
 4:status<=ticks;
 default:status<=0;
 endcase
 if(rst) begin
   words<=0;rows<=0;sum<=0;ticks<=0;beat<=0;base_x<=8'd147;
 end else begin
   if(done) rows<=rows+1'b1;
   if((words!=0 || valid) && words<100352) ticks<=ticks+1'b1;
   if(valid) begin
     words<=words+1'b1;sum<=sum+wd;
     if(beat==111) begin beat<=0;base_x<=8'd147;end
     else begin beat<=beat+1'b1;base_x<=base_x+8'd72;end
   end
 end
end
endmodule


