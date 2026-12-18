`timescale 1ns/1ps
module tb;
 logic clk=0,rst=1,valid=0,done;
 logic [31:0] weights,rom[0:100351],gold[0:895];
 logic [63:0] activations;
 logic signed [31:0] result;
 qdot dut(.*);
 always #10 clk=~clk;
 integer sent=0,seen=0;
 logic [3:0] expected=0;
 always @(posedge clk) begin
   expected<={expected[2:0],valid && sent%112==111};
   if(valid) sent<=sent+1;
 end
 always @(negedge clk) if(!rst) begin

   if(done!==expected[3]) $fatal(1,"timing");
   if(done) begin
     if(result!==gold[seen] || ^result===1'bx) $fatal(1,"row %d",seen);
     seen=seen+1;
   end
 end
 initial begin
   $readmemh("weights.hex",rom);
   $readmemh("reference.hex",gold);
   @(negedge clk); rst=0;
   for(int k=0;k<100352;k++) begin
     if(k%37==0) begin
       valid=0; @(negedge clk);

     end
     valid=1; weights=rom[k];
     for(int j=0;j<8;j++) activations[8*j+:8]=(((k%112)*8+j)*73+19)%256-128;
     @(negedge clk);


   end
   valid=0; repeat(5) @(negedge clk);
   if(seen!=896) $fatal(1,"missing rows");
   $display("PASS 896 rows / 802816 products"); $finish;
 end
endmodule


