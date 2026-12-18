// qkv_board_test.sv
// EEP 535 Lab 4
// Runs the 96-row checkpoint QKV self-test and exposes its status.
module qkv_board_test (
    input logic CLOCK_50,
    input logic [0:0] KEY,
    output wire [9:0] LEDR
);
    typedef enum logic [2:0] {FETCH_0, SEND_0, SEND_1, CHECK, DONE} state_t;
    state_t state = FETCH_0;
    logic [1:0] reset_sync = '1;
    wire reset = reset_sync[1];
    logic [6:0] row = 0, checked = 0;
    logic failed = 0;
    logic [127:0] weights_rom [0:191];
    logic [127:0] input_rom [0:1];
    logic signed [31:0] expected_rom [0:95];
    logic [127:0] tile_weights;
    logic signed [31:0] expected_sum;
    wire row_valid;
    wire signed [31:0] row_sum;
    // Fetch the second weight tile while the MAC consumes the first one.
    wire second = state == SEND_0;
    wire [7:0] address = {row, second};
    wire done = state == DONE;
    wire pass = done && !failed && checked == 7'd96;
    wire [31:0] status = {16'h5354, 6'b0, done, pass, failed, checked};
    assign LEDR = status[9:0];

    // Initialize the weight, activation, and expected-sum ROMs.
    initial begin
        $readmemh("fpga_weights/qkv.hex", weights_rom);
        $readmemh("fpga_weights/qkv_once_input.hex", input_rom);
        $readmemh("fpga_weights/qkv_once_sums.hex", expected_rom);
    end

    always_ff @(posedge CLOCK_50) begin
        reset_sync <= {reset_sync[0], !KEY[0]};
        tile_weights <= weights_rom[address];
        expected_sum <= expected_rom[row];
        if (reset) begin
            state <= FETCH_0;
            row <= 0;
            checked <= 0;
            failed <= 0;
        end else begin
            case (state)
                FETCH_0: state <= SEND_0;
                SEND_0: state <= SEND_1;
                SEND_1: state <= CHECK;
                // Check the registered result before advancing to the next row.
                CHECK: begin
                    checked <= checked + 1'b1;
                    if (!row_valid || row_sum != expected_sum)
                        failed <= 1'b1;
                    if (row == 7'd95)
                        state <= DONE;
                    else begin
                        row <= row + 1'b1;
                        state <= FETCH_0;
                    end
                end
                DONE: state <= DONE;
                default: state <= FETCH_0;
            endcase
        end
    end

    gemv_mac16 mac (
        .clk(CLOCK_50), .reset(reset),
        .tile_valid(state == SEND_0 || state == SEND_1),
        .first_tile(state == SEND_0), .last_tile(state == SEND_1),
        .lane_mask(16'hffff), .weights(tile_weights),
        .activation(input_rom[state == SEND_1]), .row_valid(row_valid), .row_sum(row_sum)
    );

`ifndef QKV_SIM
    // Expose the status to JTAG in the hardware build.
    altsource_probe #(
        .probe_width(32), .source_width(1), .instance_id("QKV0"),
        .enable_metastability("NO"), .sld_auto_instance_index("YES"),
        .source_initial_value("0")
    ) jtag_status (
        .probe(status), .source(), .source_clk(CLOCK_50), .source_ena(1'b1)
    );
`endif
endmodule
