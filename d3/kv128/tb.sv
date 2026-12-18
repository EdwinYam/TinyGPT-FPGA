module tb128;
bit clk=0,rst=1,start=0,cap=0;
always #5 clk=~clk; logic [6:0] p;
logic [5:0] pc;
logic [12:0] ix;
logic [31:0] y;
wire valid,done;
wire [9:0] i;
wire [31:0] value;
wire [26:0] addr;
wire rd,wr;
wire [255:0] wd;
wire [575:0] a,b;
wire [1151:0] prod;
logic [255:0] data;
logic dv=0;
integer tick=0;
wire stall=tick%7==2 || tick%13==5;
context128 dut(clk,rst,start,5'd23,p,cap,pc,ix,y,valid,i,value,done,addr,rd,wr,wd,stall,dv,data,a,b,prod);
mac128 m(clk,1'b1,1'b0,1'b0,512'd0,32'd0,2048'd0,,,1'b1,a,b,prod);
reg [255:0] mem[0:4095];
integer requested=0,sent=0,written=0;
localparam BASE=27'h680000+23*4096;
always @(posedge clk)begin
 tick<=tick+1;
 dv<=0;
 if(wr&&!stall)begin
  if(addr!==BASE+written)$fatal(1,"bad write");
  mem[written]<=wd;written<=written+1;
 end
 if(rd&&!stall)begin
  if(addr!==BASE+requested || requested>=p*32)$fatal(1,"bad read");
  requested<=requested+16;
 end
 if(sent<requested && tick%5!=3)begin data<=mem[sent];sent<=sent+1;dv<=1;end
 if(done)begin
  if(requested!=p*32||sent!=requested||written!=(p+1)*32)$fatal(1,"counts");
  requested<=0;sent<=0;
 end
end
reg [31:0] x[0:147455],z[0:113791];
integer count=0,err=0;
always @(negedge clk)if(valid)begin
 if(i!==count%896||value!==z[count])begin
  if(err<5)$display("ERR pos=%d count=%d index=%d %h %h",p,count,i,value,z[count]);
  err=err+1;
 end
 count=count+1;
end
initial begin
 $readmemh("kv128/in.hex",x);$readmemh("kv128/out.hex",z);
 repeat(4)@(negedge clk);rst=0;
 for(integer t=0;t<128;t++)begin
 p=t;
 for(integer j=0;j<1152;j++)begin
 @(negedge clk);cap=1;pc=j<896?7:j<1024?8:9;ix=j<896?j:j%128;y=x[t*1152+j];
 end
 @(negedge clk);cap=0;start=1;@(negedge clk);start=0;
 wait(done);@(negedge clk);@(negedge clk);
 if(t%16==15||t==1)$display("POS %d COUNT %d ERRORS %d cycles %d",t,count,err,tick);
 if(err>0)$fatal(1,"mismatch");
 end
 if(count!=113792)$fatal(1,"short");
 $display("PASS");$finish;
end
endmodule

