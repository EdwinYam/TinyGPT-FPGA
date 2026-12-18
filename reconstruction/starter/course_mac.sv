module course_mac #(
    parameter int LANES = 4
) (
    input logic clk, reset, tile_valid, first_tile, last_tile,
    input logic [LANES-1:0] mask,
    input logic [LANES*8-1:0] weights, activations,
    output logic row_valid,
    output logic signed [31:0] row_sum
);
    // TODO 03: form a signed subtotal from the enabled lanes.
    // TODO 03: accumulate valid tiles and pulse row_valid on the last tile.
    assign row_valid = 0;
    assign row_sum = 0;
endmodule
