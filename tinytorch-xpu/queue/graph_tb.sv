module graph_tb;
 logic clk=0,rst=1,wr=0,rd=0;
 logic [31:0] a=0,d=0;
 wire rv;
 wire [31:0] q;
 queue_device dut(clk,rst,a,d,wr,rd,rv,q);
 always #5 clk=!clk;
 integer f,op,addr,value,n;
 initial begin
  repeat(5)@(negedge clk);rst=0;
  f=$fopen("graph.bus","r");n=0;
  while($fscanf(f,"%d %d %d",op,addr,value)==3)begin
   @(negedge clk);a=addr;d=value;wr=op==1;rd=op!=1;
   @(negedge clk);wr=0;
   if(op==2)while(q!==value)@(negedge clk);
   if(op!=1 && (q!==value || !rv))$fatal(1,"addr %h got %h expected %h",addr,q,value);
   if(op==0 && addr>=262144)n=n+1;
   rd=0;
  end
  if(n!=187)$fatal(1,"bad count %d",n);
  $display("PASS 187 graph outputs");$finish;
 end
 initial #6000000 $fatal(1,"timeout");
endmodule
