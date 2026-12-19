`timescale 1ns/1ps
module test_pairs;
 logic clk=0,rst=1,valid=0,last=0;
 logic [511:0] w;
 logic [2047:0] x;
 wire [31:0] result;
 wire done;
 wire [1151:0] unused;
 mac128 dut(clk,rst,valid,last,w,32'h40010000,x,result,done,1'b0,576'd0,576'd0,unused);
 always #5 clk=~clk;
 integer expected[0:127];
 integer out_count=0;
 integer row,g,i,groups,zero_a,zero_b,coeff,a,b;
 always @(negedge clk) if(done)begin
  if(out_count>=128 || $signed(result)!==expected[out_count])
   $fatal(1,"bad output %d got %d expected %d",out_count,$signed(result),expected[out_count]);
  out_count=out_count+1;
 end
 initial begin
  repeat(4)@(negedge clk);
  rst=0;
  for(row=0;row<64;row=row+1)begin
   groups=(row%2)?7:38;
   zero_a=0;zero_b=0;
   for(g=0;g<groups;g=g+1)begin
    valid=0;
    repeat($urandom_range(3,0))@(negedge clk);
    valid=1;last=(g==groups-1);
    for(i=0;i<128;i=i+1)begin
     coeff=$urandom_range(15,0)-8;
     a=$urandom_range(200,0)-100;
     w[4*i+:4]=coeff+8;
     x[16*i+:16]=a;
     zero_a=zero_a+a*coeff;
    end
    @(negedge clk);
    for(i=0;i<128;i=i+1)begin
     b=$urandom_range(200,0)-100;
     x[16*i+:16]=b;
     coeff=w[4*i+:4]-8;
     zero_b=zero_b+b*coeff;
    end
    @(negedge clk);
   end
   expected[2*row]=zero_a;
   expected[2*row+1]=zero_b;
  end
  valid=0;
  repeat(25)@(negedge clk);
  if(out_count!=128)$fatal(1,"lost output");
  $display("PASS 128 independent paired sums");
  $finish;
 end
endmodule
