`timescale 1ns/1ps
module tb;
 logic clk=0,rst=1,wr=0,rd=0;
 logic [31:0] addr=0,wd=0;
 wire [31:0] data;
 wire rv;
 xpu dut(clk,rst,addr,wd,wr,rd,rv,data);
 always #5 clk=!clk;
 integer total=0;
 task automatic job(input string name);
  integer f,kind,n,timeout,checks;
  reg [31:0] a,v;
  begin
   f=$fopen({"images/",name,".bus"},"r");
   if(!f)$fatal(1,"file %s",name);
   checks=0;
   while(!$feof(f))begin
    n=$fscanf(f,"%d %d %d\n",kind,a,v);
    if(n!=3)$fatal(1,"bad record");
    addr=a;wd=v;wr=(kind!=2);rd=(kind==2);
    @(negedge clk);wr=0;rd=0;
    if(kind==1)begin
     timeout=0;
     while(dut.run && timeout<500000)begin @(negedge clk);timeout=timeout+1;end
     if(timeout>=500000)$fatal(1,"timeout %s",name);
    end else if(kind==2)begin
     if(!rv || data!==v)$fatal(1,"%s address %x expected %x got %x",name,a,v,data);
     if(a>=262144)checks=checks+1;
    end
   end
   $fclose(f);
   if(name=="overlap" && dut.simultaneous!=1024)$fatal(1,"overlap");
   if(name=="serial" && dut.simultaneous!=0)$fatal(1,"serialization");
   $display("PASS %s outputs=%0d cycles=%0d simultaneous=%0d",name,checks,dut.cycles,dut.simultaneous);
   total=total+checks;
  end
 endtask
 initial begin
  repeat(6)@(negedge clk);rst=0;
  job("serial");job("overlap");job("train");job("edge");job("transpose");
  job("fault1");job("fault2");job("fault3");job("fault4");job("fault5");job("fault6");
  $display("PASS ALL %0d",total);$finish;
 end
endmodule
