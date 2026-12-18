// tinygpt_de1.sv
// Bo-Wen Chen | EEP 535 Lab 4 | December 2026
// Maps the board switches, keys, LEDs, and HEX displays to the inference core.
module tinygpt_de1 #(
    parameter integer STEP_CYCLES = 20000000,
    parameter integer DEBOUNCE_CYCLES = 250000,
    parameter integer KV_BITS = 32
) (
    input logic CLOCK_50,
    input logic [3:0] KEY,
    input logic [9:0] SW,
    output wire [9:0] LEDR,
    output wire [6:0] HEX0, HEX1, HEX2, HEX3, HEX4, HEX5
);
    logic [3:0] key_meta = '1, key_sync = '1;
    logic [2:0] key_pressed = 0, key_previous = 0;
    localparam integer DEBOUNCE_BITS = $clog2(DEBOUNCE_CYCLES);
    localparam logic [DEBOUNCE_BITS-1:0] KEY_TICKS = DEBOUNCE_BITS'(DEBOUNCE_CYCLES - 1);
    logic [DEBOUNCE_BITS-1:0] debounce [0:2];
    logic [1:0] startup = '1;
    wire [10:0] jtag_command;
    logic [10:0] command_meta = 0, command_sync = 0;
    logic command_last = 0;
    wire command_new = command_sync[10] != command_last;
    wire reset = startup[1] || !key_sync[3] || (command_new && command_sync[9:8] == 3);
    wire append = (key_pressed[0] && !key_previous[0] && !SW[7]) ||
                  (command_new && command_sync[9:8] == 1 && !command_sync[7]);
    wire start = (key_pressed[1] && !key_previous[1]) ||
                 (command_new && command_sync[9:8] == 2);
    wire toggle_pause = (key_pressed[2] && !key_previous[2]) ||
                        (command_new && command_sync[9:8] == 0);
    wire [6:0] input_char = command_new ? command_sync[6:0] : SW[6:0];
    wire busy, done, char_valid;
    wire [6:0] output_char;
    wire [5:0] prompt_length;
    logic [24*8-1:0] story = 0;
    logic [5:0] received = 0;
    logic [31:0] busy_cycles = 0;
    wire paused;
    wire [6:0] scroll_offset;
    logic [16*7-1:0] prompt_text = 0;
    wire [41:0] scrolling, input_frame;
    wire [49:0] display_status = {paused, scroll_offset, scrolling};
    wire [255:0] status = {16'h5447, busy_cycles, received, done, busy, prompt_length,
                            command_last, 1'b0, story};

    assign LEDR = {done, busy || (done && paused), SW[7:0]};
    assign {HEX5, HEX4, HEX3, HEX2, HEX1, HEX0} = done ? scrolling : input_frame;

    tinygpt_core #(.KV_BITS(KV_BITS)) model (
        .clk(CLOCK_50), .reset(reset), .append(append), .start(start), .input_char(input_char),
        .profile(command_new ? command_sync[0] : SW[9]),
        .busy(busy), .done(done), .char_valid(char_valid), .output_char(output_char),
        .prompt_length(prompt_length)
    );

    seg7 input_low(.value(SW[3:0]), .hex(input_frame[6:0]));
    seg7 input_high(.value(SW[7:4]), .hex(input_frame[13:7]));
    seg7 length_low(.value(prompt_length[3:0]), .hex(input_frame[20:14]));
    seg7 length_high(.value({2'b00, prompt_length[5:4]}), .hex(input_frame[27:21]));
    assign input_frame[34:28] = 7'b1111111;
    ascii_seg7 preview(.ascii(SW[7] ? 7'h2d : SW[6:0]), .hex(input_frame[41:35]));

    story_marquee #(.STEP_CYCLES(STEP_CYCLES)) marquee (
        .clk(CLOCK_50), .reset(reset), .done(done), .toggle_pause(toggle_pause),
        .prompt(prompt_text), .prompt_length(prompt_length),
        .story(story), .paused(paused), .offset(scroll_offset), .frame(scrolling)
    );
    altsource_probe #(
        .probe_width(256), .source_width(11), .instance_id("TGPT"),
        .enable_metastability("NO"), .sld_auto_instance_index("YES"),
        .source_initial_value("0")
    ) debug_io (
        .probe(status), .source(jtag_command), .source_clk(CLOCK_50), .source_ena(1'b1)
    );

    altsource_probe #(
        .probe_width(50), .source_width(0), .instance_id("DISP"),
        .enable_metastability("NO"), .sld_auto_instance_index("YES")
    ) debug_display (
        .probe(display_status), .source(), .source_clk(CLOCK_50), .source_ena(1'b1)
    );
    // Sample the mechanical buttons on the board clock before decoding commands.
    always_ff @(posedge CLOCK_50) begin
        startup <= {startup[0], 1'b0};
        key_meta <= KEY;
        key_sync <= key_meta;
        command_meta <= jtag_command;
        command_sync <= command_meta;
        command_last <= command_sync[10];
        key_previous <= key_pressed;
        for (integer key_index = 0; key_index < 3; key_index++) begin
            if (startup[1] || key_pressed[key_index] == !key_sync[key_index])
                debounce[key_index] <= 0;
            else if (debounce[key_index] == KEY_TICKS) begin
                debounce[key_index] <= 0;
                key_pressed[key_index] <= !key_sync[key_index];
            end else
                debounce[key_index] <= debounce[key_index] + 1'b1;
        end

        if (reset) begin
            story <= 0;
            received <= 0;
            busy_cycles <= 0;
            prompt_text <= 0;
        end else begin
            // Mirror the core's IDLE append so the marquee can show the prompt too.
            if (append && !busy && !done && prompt_length < 16)
                prompt_text[prompt_length[3:0]*7 +: 7] <= input_char;
            if (busy)
                busy_cycles <= busy_cycles + 1'b1;
            if (char_valid && received < 24) begin
                story[184-{received[4:0], 3'b0} +: 8] <= {1'b0, output_char};
                received <= received + 1'b1;
            end
        end
    end
endmodule


