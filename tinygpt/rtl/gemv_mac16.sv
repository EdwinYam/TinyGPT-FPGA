// gemv_mac16.sv
// Bo-Wen Chen | EEP 535 Lab 4 | December 2026
// Reduces sixteen signed byte products and accumulates a row across tiles.
module gemv_mac16 (
    input  logic         clk,
    input  logic         reset,
    input  logic         tile_valid,
    input  logic         first_tile,
    input  logic         last_tile,
    input  logic [15:0]  lane_mask,
    input  logic [127:0] weights,
    input  logic [127:0] activation,
    output logic         row_valid,
    output logic signed [31:0] row_sum
);
    wire signed [15:0] products [0:15];
    wire signed [16:0] pairs [0:7];
    wire signed [17:0] quads [0:3];
    wire signed [18:0] octets [0:1];
    wire signed [19:0] tile_sum;
    logic signed [31:0] accumulator;
    wire signed [31:0] extended_tile;
    wire signed [31:0] next_sum;

    genvar lane, pair, quad, octet;
    generate
        for (lane = 0; lane < 16; lane++) begin : g_lane
            assign products[lane] = lane_mask[lane]
                ? $signed(weights[lane*8 +: 8]) * $signed(activation[lane*8 +: 8])
                : 16'sd0;
        end
        for (pair = 0; pair < 8; pair++) begin : g_pair
            assign pairs[pair] = products[2*pair] + products[2*pair+1];
        end
        for (quad = 0; quad < 4; quad++) begin : g_quad
            assign quads[quad] = pairs[2*quad] + pairs[2*quad+1];
        end
        for (octet = 0; octet < 2; octet++) begin : g_octet
            assign octets[octet] = quads[2*octet] + quads[2*octet+1];
        end
    endgenerate
    assign tile_sum = octets[0] + octets[1];
    assign extended_tile = {{12{tile_sum[19]}}, tile_sum};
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

