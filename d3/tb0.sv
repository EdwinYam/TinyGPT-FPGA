`timescale 1ns/1ps
module tb0;
logic clk=0,rst=1,wr=0,rd=0,dv=0,stall=0;
logic [31:0] addr=0,wd=0;
wire rv,reading;
wire [31:0] hostdata;
wire [26:0] ramaddr;
logic [255:0] data;
logic [255:0] rom[0:232959];
layer0 dut(.*);
always #5 clk=~clk;
integer request,response,base,f,cycles=0;
always @(negedge clk) begin
 if(rst) begin request=0;response=0;end
 else begin
 cycles=cycles+1;
 if(cycles>650000)$fatal(1,"timeout pc=%d",dut.pc);
 dv=response<request && cycles%9!=0;
 if(dv)begin
 data=rom[base+response];response=response+1;
 end
 stall=(cycles%17==0);
 end
end
always @(posedge clk) if(reading && !stall) begin
 if(request==response)begin
 request=0;response=0;
 base=ramaddr-27'h0800000;
 if(base>=6083840)base=base-6083840+164864;
 else base=base-2127104;
 end
 request=request+16;
end
initial begin
 $readmemh("simweights.hex",rom);
 repeat(4) @(negedge clk);rst=0;
 for(integer t=0;t<2;t=t+1)begin
  wd=t;wr=1;@(negedge clk);wr=0;
  wait(dut.state==0);@(negedge clk);
  $display("pos=%d cycles=%d front=%d",t,dut.cycles,dut.front);
  f=$fopen(t==0?"sim0.hex":"sim1.hex","w");
  for(integer i=0;i<20224;i=i+1)$fdisplay(f,"%08x",dut.scratchA[i]);
  $fclose(f);
 end
 $finish;
end
endmodule

