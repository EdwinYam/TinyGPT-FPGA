// gemv_mac16.sv
// Bo-Wen Chen | EEP 535 Lab 4 | December 2026
// Reduces thirty-two signed byte products and accumulates a row across tiles.
module gemv_mac16 (
    input  logic         clk,
    input  logic         reset,
    input  logic         tile_valid,
    input  logic         first_tile,
    input  logic         last_tile,
    input  logic [31:0]  lane_mask,
    input  logic [255:0] weights,
    input  logic [255:0] activation,
    output logic         row_valid,
    output logic signed [31:0] row_sum
);
    wire signed [15:0] products [0:31];
    wire signed [16:0] sum_l1 [0:15];
    wire signed [17:0] sum_l2 [0:7];
    wire signed [18:0] sum_l3 [0:3];
    wire signed [19:0] sum_l4 [0:1];
    wire signed [20:0] sum_l5 [0:0];
    logic signed [31:0] accumulator;
    wire signed [31:0] extended_tile = {{11{sum_l5[0][20]}}, sum_l5[0]};
    wire signed [31:0] next_sum;

    genvar lane, node1, node2, node3, node4, node5;
    generate
        for (lane = 0; lane < 32; lane++) begin : g_lane
            assign products[lane] = lane_mask[lane]
                ? $signed(weights[lane*8 +: 8]) * $signed(activation[lane*8 +: 8])
                : 16'sd0;
        end
        for (node1 = 0; node1 < 16; node1++) begin : g_level1
            assign sum_l1[node1] = products[2*node1] + products[2*node1+1];
        end
        for (node2 = 0; node2 < 8; node2++) begin : g_level2
            assign sum_l2[node2] = sum_l1[2*node2] + sum_l1[2*node2+1];
        end
        for (node3 = 0; node3 < 4; node3++) begin : g_level3
            assign sum_l3[node3] = sum_l2[2*node3] + sum_l2[2*node3+1];
        end
        for (node4 = 0; node4 < 2; node4++) begin : g_level4
            assign sum_l4[node4] = sum_l3[2*node4] + sum_l3[2*node4+1];
        end
        for (node5 = 0; node5 < 1; node5++) begin : g_level5
            assign sum_l5[node5] = sum_l4[2*node5] + sum_l4[2*node5+1];
        end
    endgenerate
    // Start a new row on the first tile; otherwise retain the preceding partial sum.
    assign next_sum = first_tile ? extended_tile : accumulator + extended_tile;

    always_ff @(posedge clk) begin
        if (reset) begin
            accumulator <= '0;
            row_sum <= '0;
            row_valid <= 1'b0;
        end else begin
            row_valid <= tile_valid && last_tile;
            if (tile_valid) begin
                accumulator <= next_sum;
                if (last_tile)
                    row_sum <= next_sum;
            end
        end
    end
endmodule

