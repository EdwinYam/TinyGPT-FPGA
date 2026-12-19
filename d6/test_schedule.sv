`timescale 1ns/1ps
// Differential test. Run each real ROM pair twice with identical data,
// first serially, then with random DDR gaps and the dependency queue.
module test_schedule;
 logic clk=0,rst=1,dv=0,stall=0;
 wire rd,wr,rv;
 wire [26:0] address;
 wire [255:0] wd;
 wire [7:0] burst;
 wire [31:0] hostdata;
 logic [255:0] data;
 decoder24 dut(clk,rst,32'd0,32'd0,1'b0,1'b0,rv,hostdata,address,rd,
              stall,dv,data,wr,wd,burst);
 always #5 clk=!clk;
 integer pending,returns;
 logic [31:0] gold[0:9727],peak0,peak1;
 task automatic run_pair(input integer pc,input integer rows,input integer base,input integer mask);
  integer i,j,ticks;
  begin
   rst=1;dv=0;stall=0;pending=0;returns=0;
   repeat(6)@(negedge clk);
   for(i=0;i<2*rows;i=i+1) dut.scratchA[(i%2)*8192+base+i/2]=(i*65537)%900001-450000;
   for(i=0;i<2048;i=i+1)for(j=0;j<8;j=j+1)dut.page[i][32*j+:32]=65536+i*8+j;
   for(i=0;i<128;i=i+1)for(j=0;j<128;j=j+1)dut.vectors[i][16*j+:16]=(i*503+j*107)%256-128;
   dut.steps[0]=123456;dut.steps[1]=234567;
   rst=0;dut.groups=mask;dut.pc=pc;dut.state=1;dut.seq=0;
   ticks=0;
   while(!(dut.state==1 && dut.pc==pc+2))begin
    @(posedge clk);
    if(rd&&!stall)pending=pending+16;
    if(dv)begin pending=pending-1;returns=returns+1;end
    if(dut.dispatch && dut.valid)$fatal(1,"issue conflict");
    if(dut.write_vec && dut.commit)$fatal(1,"write conflict");
    @(negedge clk);
    ticks=ticks+1;
    if(ticks>250000)$fatal(1,"timeout");
    stall=$urandom_range(4,0)==0;
    dv=pending>0 && $urandom_range(5,0)>0;
    for(j=0;j<8;j=j+1)data[32*j+:32]=returns%33==0?32'h81118222:32'h378acafe+returns*15731+j*831;
   end
   for(i=0;i<2*rows;i=i+1)begin
    if(!mask)begin
     gold[i]=dut.scratchA[(i%2)*8192+base+i/2];
     if(^gold[i]===1'bx)$fatal(1,"unknown serial output at %d",i);
    end else if(dut.scratchA[(i%2)*8192+base+i/2]!==gold[i])$fatal(1,"pc %d mismatch %d",pc,i);
   end
   if(pc==33)begin
    if(!mask)begin peak0=dut.peaks[0];peak1=dut.peaks[1];end
    else if(peak0!==dut.peaks[0] || peak1!==dut.peaks[1])$fatal(1,"peak mismatch");
   end
   if(mask && (dut.stores!==rows*2 || dut.pairs!==1))$fatal(1,"join count");
   $display("pc=%d mask=%d cycles=%d stores=%d",pc,mask,ticks,dut.stores);
  end
 endtask
 initial begin
  run_pair(26,896,0,0);run_pair(26,896,0,7);
  run_pair(33,4864,3072,0);run_pair(33,4864,3072,7);
  run_pair(37,896,0,0);run_pair(37,896,0,7);
  $display("PASS 13312 vector results");$finish;
 end
endmodule
