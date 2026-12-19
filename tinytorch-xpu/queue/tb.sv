module tb;
 logic clk=0,rst=1,wr=0,rd=0;
 logic [31:0] a=0,d=0;
 wire rv;
 wire [31:0] q;
 queue_device dut(clk,rst,a,d,wr,rd,rv,q);
 always #5 clk=!clk;
 task put(input integer addr,value);
  @(negedge clk);a=addr;d=value;wr=1;
  @(negedge clk);wr=0;
 endtask
 task check(input integer addr,value);
  @(negedge clk);a=addr;rd=1;
  @(negedge clk);rd=0;
  if(q!==value || !rv)$fatal(1,"addr %h got %h expected %h",addr,q,value);
 endtask
 task desc(input integer i,op,n,b,k);
  put('h2100+16*i,op);put('h2104+16*i,n);
  put('h2108+16*i,b);put('h210c+16*i,k);
 endtask
 integer i;
 initial begin
  repeat(5)@(negedge clk);rst=0;
  check('h2000,'h58505533);
  put('h8000,123);put('h8004,65535);
  desc(0,1,1,8191,2);desc(1,2,1,8191,2);
  desc(2,1,1,65535,2);desc(3,0,0,0,0);
  put('h2004,4);repeat(40)@(negedge clk);
  check('h2008,4);check('h2204,0);check('h2214,0);
  check('h2224,256);check('h2234,256);
  check('h47ffc,123);check('h48000,65535);
  check('h8000,123);check('h8004,65535);
  put('h200c,4);
  put('h1010,255);put('h1014,0);put('h1018,0);put('h101c,0);
  for(i=0;i<16;i=i+1)desc(i,256,3,0,0);
  put('h2004,20);put('h2004,21);
  repeat(500)@(negedge clk);
  check('h2010,1);check('h2008,20);check('h2230,19);check('h2234,0);
  put('h200c,20);put('h2004,4);repeat(500)@(negedge clk);
  check('h2008,4);check('h2230,3);check('h2234,0);
  put('h200c,5);check('h2010,2);
  $display("PASS queue DMA wrap credits faults loop");$finish;
 end
endmodule
