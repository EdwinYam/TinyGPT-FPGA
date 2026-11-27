`timescale 1ns/1ps
module gemv_mac16_tb;
    logic clk = 0;
    always #10 clk = ~clk;

    logic reset = 1, tile_valid = 0, first_tile = 0, last_tile = 0;
    logic [15:0] lane_mask = '1;
    logic [127:0] weights = '0, activation = '0;
    logic row_valid;
    logic signed [31:0] row_sum;
    logic [127:0] qkv [0:191];
    logic [127:0] input_tiles [0:1];
    logic signed [31:0] expected [0:95];

    gemv_mac16 dut (.*);

    task automatic send_tile(input logic first, input logic last,
                             input logic [127:0] w, input logic [127:0] x,
                             input logic [15:0] mask,
                             input logic signed [31:0] want);
        @(negedge clk);
        tile_valid = 1;
        first_tile = first;
        last_tile = last;
        weights = w;
        activation = x;
        lane_mask = mask;
        @(posedge clk);
        #1;
        if (row_valid !== last || (last && row_sum !== want))
            $fatal(1, "row_valid=%b sum=%0d expected valid=%b sum=%0d",
                   row_valid, row_sum, last, want);
    endtask

    initial begin
        $readmemh("fpga_weights/qkv.hex", qkv);
        $readmemh("fpga_weights/qkv_once_input.hex", input_tiles);
        $readmemh("fpga_weights/qkv_once_sums.hex", expected);
        repeat (2) @(negedge clk);
        reset = 0;

        send_tile(1, 1, {16{8'h80}}, {16{8'h80}}, 16'hffff, 32'sd262144);
        send_tile(1, 1, {16{8'h80}}, {16{8'h7f}}, 16'h0007, -32'sd48768);
        for (int row = 0; row < 96; row++) begin
            send_tile(1, 0, qkv[2*row], input_tiles[0], 16'hffff, 0);
            if (row == 0) begin
                @(negedge clk);
                tile_valid = 0;
                last_tile = 1;
                @(posedge clk);
                #1;
                if (row_valid !== 0)
                    $fatal(1, "Bubble emitted a row");
            end
            send_tile(0, 1, qkv[2*row+1], input_tiles[1], 16'hffff, expected[row]);
        end
        $display("PASS: 96 checkpoint QKV sums, signed extremes, masking, and bubble");
        $finish;
    end
endmodule
