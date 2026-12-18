`timescale 1ns/1ps
module course_mac_tb;
    logic clk = 0, reset = 1, tile_valid, first_tile, last_tile;
    logic [3:0] mask = 4'b0101;
    logic [31:0] weights = {8'd100, 8'd3, 8'd100, -8'sd2};
    logic [31:0] activations = {8'd100, 8'd4, 8'd100, 8'd5};
    logic row_valid;
    logic signed [31:0] row_sum;
    always #5 clk = !clk;
    course_mac dut (.*);

    task automatic send(input logic valid, first, last);
        @(negedge clk);
        tile_valid = valid;
        first_tile = first;
        last_tile = last;
        @(posedge clk);
        #1;
    endtask

    initial begin
        @(negedge clk);
        reset = 0;
        send(1, 1, 0);
        if (row_valid !== 0) $fatal(1, "Premature row_valid");
        send(0, 0, 1);
        if (row_valid !== 0) $fatal(1, "Invalid tile changed status");
        send(1, 0, 1);
        if (row_valid !== 1 || row_sum !== 4) $fatal(1, "Expected two masked subtotals of 2");
        send(1, 1, 1);
        if (row_valid !== 1 || row_sum !== 2) $fatal(1, "First tile failed to reset accumulator");
        send(0, 0, 0);
        if (row_valid !== 0) $fatal(1, "Valid did not clear");
        $display("PASS masked signed MAC, gap, first/last and back-to-back row");
        $finish;
    end
endmodule
