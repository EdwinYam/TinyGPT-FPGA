`timescale 1ns/1ps
module test_profiler;
localparam IDLE=0,FETCH=1,DECODE=2,STREAM=3,WAITDIV=5,MAT=6,LOAD=9,ATT=10,RESTART=11,TAIL=12;
logic clk=0,rst=1,wr=0,reading=0,writing=0,stall=0,dv=0,fire=0,attmac=0,attread=0,padded=0;
logic [31:0] addr=0,wd=0,issued=0,got=0,limit=16;
logic [7:0] pc=0,op=0,position=0,layer=0,beat=0,state=0;
logic [31:0] prof_count[0:63];
`include "profiler.svh"
always #5 clk=~clk;
task tick; @(negedge clk); endtask
initial begin
 tick; tick; rst=0; wr=1; tick; wr=0;
 state=MAT; pc=32; layer=23; stall=1; reading=1; tick;
 stall=0; tick; reading=0; issued=16; tick;
 dv=1; repeat(16)begin tick; beat=beat+1;got=got+1;end
 dv=0; state=ATT; pc=10; writing=1; stall=1; tick;
 stall=0; tick; writing=0; attmac=1; tick; attmac=0;
 state=DECODE; op=255; pc=48; tick; state=IDLE; tick; tick;
 if(prof_count[1]!==23 || prof_count[2]!==1 || prof_count[3]!==16 ||
    prof_count[4]!==1 || prof_count[5]!==1 || prof_count[6]!==1 ||
    prof_count[7]!==1 || prof_count[30]!==1 || prof_count[10]!==3 ||
    prof_count[14]!==1 || prof_count[63]!==22 || prof_count[26]!==16)
    $fatal(1,"bad counts");
 wr=1; tick; wr=0; tick; tick;
 for(integer i=1;i<64;i=i+1) if(prof_count[i]!==0) $fatal(1,"reset");
 $display("PASS profiler"); $finish;
end
endmodule
