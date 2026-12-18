module tb;
bit clk=0,rst=1,start=0,cap=0;
logic [2:0] p;
logic [5:0] pc;
logic [12:0] ix;
logic [31:0] y;
wire valid,done;
wire [9:0] i;
wire [31:0] value;
context8 dut(clk,rst,start,5'd23,p,cap,pc,ix,y,valid,i,value,done);
reg [31:0] x[0:9215],z[0:6271];
integer count=0,err=0;
always #5 clk=~clk;
always @(negedge clk)if(valid)begin
 if(i!==count%896||value!==z[count])begin
  if(err<4)$display("ERR %d %d %h %h",count,i,value,z[count]);
  err=err+1;
 end
 count=count+1;
end
initial begin
 $readmemh("self16/in.hex",x);$readmemh("self16/out.hex",z);
 repeat(4)@(negedge clk);rst=0;
 for(integer t=0;t<8;t++)begin
 p=t;
 for(integer j=0;j<1152;j++)begin
 @(negedge clk);cap=1;pc=j<896?7:j<1024?8:9;ix=j<896?j:j%128;y=x[t*1152+j];
 end
 @(negedge clk);cap=0;start=1;@(negedge clk);start=0;
 wait(done);@(negedge clk);@(negedge clk);
 end
 $display("COUNT %d ERRORS %d",count,err);$finish;
end
endmodule
