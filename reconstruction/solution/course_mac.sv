module course_mac #(
    parameter int LANES = 4
) (
    input logic clk, reset, tile_valid, first_tile, last_tile,
    input logic [LANES-1:0] mask,
    input logic [LANES*8-1:0] weights, activations,
    output logic row_valid,
    output logic signed [31:0] row_sum
);
    logic signed [31:0] subtotal, accumulator, next_sum;
    always_comb begin
        subtotal = 0;
        for (int lane = 0; lane < LANES; lane++) begin
            if (mask[lane])
                subtotal += $signed(weights[lane*8+:8]) * $signed(activations[lane*8+:8]);
        end
        next_sum = (first_tile ? 32'sd0 : accumulator) + subtotal;
    end
    always_ff @(posedge clk) begin
        if (reset) begin
            accumulator <= 0;
            row_sum <= 0;
            row_valid <= 0;
        end else begin
            row_valid <= tile_valid && last_tile;
            if (tile_valid) begin
                accumulator <= next_sum;
                if (last_tile) row_sum <= next_sum;
            end
        end
    end
endmodule
