`timescale 1ns/1ps
module tb;
 logic clk=0,rst=1,start=0,waitrequest=0,readdatavalid=0;
 logic [31:0] base=32'h10000000;
 logic [255:0] readdata=0,expected=0;
 wire [31:0] address,cycles,beats;
 wire [4:0] burstcount;
 wire [255:0] checksum;
 wire read,busy,done;
 integer n,t,sent,returned;
 ddr_probe #(.BURSTS(1024)) dut(.*);
 always #5 clk=~clk;
 initial begin
 repeat(3) @(negedge clk);
 rst=0;
 for(n=0;n<2;n=n+1) begin
   start=1; @(negedge clk); start=0;
   sent=0; returned=0; expected=0;
   for(t=0;!done && t<50000;t=t+1) begin
     waitrequest=(t%7==2);
     readdatavalid=(returned<sent && t>20 && (n==0 || t%5!=0));
     readdata={8{32'h12340000+returned*returned}};
     if(read && (address!==base+sent*32 || burstcount!==16)) $fatal(1,"command");
     if(read && !waitrequest) sent=sent+16;
     if(readdatavalid) begin returned=returned+1; expected=expected^readdata; end
     @(negedge clk);
   end
   if(!done || sent!=16384 || returned!=16384 || beats!==16384 || cycles!==t || checksum!==expected) $fatal(1,"bad result");
   $display("PASS beats=%d cycles=%d synthetic GB/s=%f",beats,cycles,3.2*beats/cycles);
   readdatavalid=0;
 end
 $finish;
 end
endmodule
