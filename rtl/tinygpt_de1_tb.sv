`timescale 1ns/1ps
module tinygpt_de1_tb;
    logic CLOCK_50 = 0;
    always #10 CLOCK_50 = ~CLOCK_50;
    logic [3:0] KEY = '1;
    logic [9:0] SW = 0;
    wire [9:0] LEDR;
    wire [6:0] HEX0, HEX1, HEX2, HEX3, HEX4, HEX5;
    tinygpt_de1 #(.STEP_CYCLES(64), .DEBOUNCE_CYCLES(8)) dut (.*);

    logic [127:0] expected [0:15], expected_creative [0:15];
    wire [41:0] first_frame, second_frame;
    genvar column;
    generate
        for (column = 0; column < 6; column++) begin : g_expected
            ascii_seg7 first(.ascii(expected[0][120-column*8 +: 7]),
                            .hex(first_frame[(5-column)*7 +: 7]));
            ascii_seg7 second(.ascii(expected[0][112-column*8 +: 7]),
                             .hex(second_frame[(5-column)*7 +: 7]));
        end
    endgenerate

    task automatic press(input int button);
        @(negedge CLOCK_50);
        KEY[button] = 0;
        repeat (13) @(negedge CLOCK_50);
        KEY[button] = 1;
        repeat (13) @(negedge CLOCK_50);
    endtask

    initial begin
        $readmemh("inference_rom/expected_general.hex", expected);
        $readmemh("inference_rom/expected_creative.hex", expected_creative);
        repeat (5) @(negedge CLOCK_50);
        SW = 10'h4f;
        #1;
        if ({HEX5, HEX1, HEX0} !== 21'b1000000_0011001_0001110)
            $fatal(1, "O input preview and ASCII hex disagree");
        press(0);
        SW = 10'h6e;
        #1;
        if ({HEX5, HEX1, HEX0} !== 21'b0101011_0000010_0000110)
            $fatal(1, "Lowercase n input preview and ASCII hex disagree");
        press(0);
        SW = 10'h63; press(0);
        SW = 10'h65; press(0);
        if (dut.prompt_length !== 4 || {HEX3, HEX2} !== 14'b1000000_0011001)
            $fatal(1, "Prompt count did not reach four");
        press(1);
        wait (LEDR[9]);
        repeat (2) @(negedge CLOCK_50);
        if (dut.story !== expected[0] ||
            {HEX5, HEX4, HEX3, HEX2, HEX1, HEX0} !==
                first_frame || LEDR[8])
            $fatal(1, "First frame does not match the first six characters");

        wait (dut.scroll_offset == 1);
        @(negedge CLOCK_50);
        if ({HEX5, HEX4, HEX3, HEX2, HEX1, HEX0} !==
                second_frame)
            $fatal(1, "Second frame does not match characters two through seven");
        press(2);
        if (!dut.paused || !LEDR[8])
            $fatal(1, "KEY[2] did not pause");
        repeat (150) @(negedge CLOCK_50);
        if (dut.scroll_offset !== 1 || {HEX5, HEX4, HEX3, HEX2, HEX1, HEX0} !==
                second_frame)
            $fatal(1, "Paused display changed");
        press(2);
        if (dut.paused || LEDR[8])
            $fatal(1, "KEY[2] did not resume");
        wait (dut.scroll_offset == 16);
        @(negedge CLOCK_50);
        if ({HEX5, HEX4, HEX3, HEX2, HEX1, HEX0} !== {42{1'b1}})
            $fatal(1, "Missing blank interval between repetitions");
        wait (dut.scroll_offset == 0);
        @(negedge CLOCK_50);
        if ({HEX5, HEX4, HEX3, HEX2, HEX1, HEX0} !==
                first_frame)
            $fatal(1, "Marquee did not wrap to its first frame");
        press(3);
        if (dut.prompt_length !== 0 || LEDR[9] || dut.received !== 0 || dut.paused)
            $fatal(1, "KEY[3] did not restore input mode");
        SW = 10'h274; press(0);
        SW = 10'h268; press(0);
        SW = 10'h265; press(0);
        press(1);
        SW[9] = 0;
        wait (LEDR[9]);
        repeat (2) @(negedge CLOCK_50);
        if (dut.story !== expected_creative[7])
            $fatal(1, "SW[9] did not select and retain the creative checkpoint");
        $display("PASS: hex and glyph preview, both SW[9] models, marquee, pause, resume, wrap and reset");
        $finish;
    end

    initial begin
        repeat (400000) @(negedge CLOCK_50);
        $fatal(1, "Board UI timeout");
    end
endmodule

// Tie off the optional JTAG input to exercise the standalone path.
module altsource_probe #(
    parameter probe_width = 1, source_width = 1, instance_id = "",
    enable_metastability = "", sld_auto_instance_index = "", source_initial_value = ""
)(
    input wire [probe_width-1:0] probe,
    output wire [source_width-1:0] source,
    input wire source_clk, source_ena
);
    assign source = '0;
endmodule




