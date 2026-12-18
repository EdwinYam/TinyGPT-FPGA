// tinygpt_de1_tb.sv
// EEP 535 Lab 4
// Checks physical controls, profile selection and display behavior with JTAG tied off.
`timescale 1ns/1ps
module tinygpt_de1_tb;
    bit test_passed = 0;
    logic CLOCK_50 = 0;
    always #10 CLOCK_50 = ~CLOCK_50;
    logic [3:0] KEY = '1;
    logic [9:0] SW = 0;
    wire [9:0] LEDR;
    wire [6:0] HEX0, HEX1, HEX2, HEX3, HEX4, HEX5;
    tinygpt_de1 #(.STEP_CYCLES(64), .DEBOUNCE_CYCLES(8)) dut (.*);

    localparam integer OUTPUT_CHARS = 24;
    localparam integer PLEN = 4;  // the typed prompt is "Once"
    string PROMPT = "Once";
    // One marquee loop: prompt, generated text, six blank cells.
    localparam integer LOOP = PLEN + OUTPUT_CHARS + 6;
    logic [OUTPUT_CHARS*8-1:0] expected [0:15], expected_creative [0:15];
    wire [41:0] display = {HEX5, HEX4, HEX3, HEX2, HEX1, HEX0};

    // Reference frame: the six glyphs expected at a given marquee offset.
    function automatic logic [6:0] cell_at(input integer index);
        integer wrapped = index % LOOP;
        if (wrapped < PLEN)
            return PROMPT[wrapped][6:0];
        if (wrapped < PLEN + OUTPUT_CHARS)
            return expected[0][(OUTPUT_CHARS-1-(wrapped-PLEN))*8 +: 7];
        return 7'h20;
    endfunction
    logic [6:0] reference_ascii [0:5];
    wire [41:0] reference_frame;
    genvar column;
    generate
        for (column = 0; column < 6; column++) begin : g_expected
            ascii_seg7 glyph(.ascii(reference_ascii[column]),
                             .hex(reference_frame[(5-column)*7 +: 7]));
        end
    endgenerate

    // Hold an active-low key through the synchronizer and debounce window.
    task automatic press(input int button);
        @(negedge CLOCK_50);
        KEY[button] = 0;
        repeat (13) @(negedge CLOCK_50);
        KEY[button] = 1;
        repeat (13) @(negedge CLOCK_50);
    endtask

    // Compare the six HEX digits with the reference frame at this offset.
    task automatic expect_frame(input integer offset, input string what);
        for (int c = 0; c < 6; c++) reference_ascii[c] = cell_at(offset + c);
        #1;
        if (display !== reference_frame)
            $fatal(1, "%s: offset %0d shows %h, expected %h", what, offset, display, reference_frame);
    endtask

    initial begin
        $readmemh("inference_rom/expected_general.hex", expected);
        $readmemh("inference_rom/expected_creative.hex", expected_creative);
        repeat (5) @(negedge CLOCK_50);
        // Monitor the status while pressing start on an empty prompt.
        fork
            begin
                repeat (40) begin
                    @(negedge CLOCK_50);
                    if (LEDR[8] || LEDR[9] || dut.prompt_length !== 0)
                        $fatal(1, "Empty prompt launched inference");
                end
            end
            press(1);
        join
        $display("PASS: empty prompt remains idle after KEY[1]");

        // A 17th prompt character must be ignored.
        SW = 10'h41;
        repeat (17) press(0);
        if (dut.prompt_length !== 16)
            $fatal(1, "Prompt limit is not 16 (length %0d)", dut.prompt_length);
        press(3);
        $display("PASS: prompt input stops at 16 characters");

        // Enter the standard prompt and compare glyph and hexadecimal previews.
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
        if (dut.story !== expected[0] || dut.received !== OUTPUT_CHARS || LEDR[8])
            $fatal(1, "Generated text does not match the reference");
        // The marquee starts with the typed prompt, not the generated text.
        expect_frame(0, "First frame (prompt first)");

        // Check the next frame, then verify that pause holds the frame and offset.
        wait (dut.scroll_offset == 1);
        @(negedge CLOCK_50);
        expect_frame(1, "Second frame");
        press(2);
        if (!dut.paused || !LEDR[8])
            $fatal(1, "KEY[2] did not pause");
        repeat (150) @(negedge CLOCK_50);
        if (dut.scroll_offset !== 1)
            $fatal(1, "Paused display changed");
        expect_frame(1, "Paused frame");
        press(2);
        if (dut.paused || LEDR[8])
            $fatal(1, "KEY[2] did not resume");
        // Prompt -> generated text boundary, blank interval, then wrap to the first frame.
        wait (dut.scroll_offset == PLEN);
        @(negedge CLOCK_50);
        expect_frame(PLEN, "First generated character");
        wait (dut.scroll_offset == PLEN + OUTPUT_CHARS);
        @(negedge CLOCK_50);
        if (display !== {42{1'b1}})
            $fatal(1, "Missing blank interval between repetitions");
        wait (dut.scroll_offset == LOOP - 1);
        @(negedge CLOCK_50);
        expect_frame(LOOP - 1, "Last frame before wrap");
        wait (dut.scroll_offset == 0);
        @(negedge CLOCK_50);
        expect_frame(0, "Marquee did not wrap to its first frame");
        press(3);
        if (dut.prompt_length !== 0 || LEDR[9] || dut.received !== 0 || dut.paused)
            $fatal(1, "KEY[3] did not restore input mode");
        // Launch the creative prompt and flip the mode switch during inference.
        SW = 10'h274; press(0);
        SW = 10'h268; press(0);
        SW = 10'h265; press(0);
        press(1);
        SW[9] = 0;
        wait (LEDR[9]);
        repeat (2) @(negedge CLOCK_50);
        if (dut.story !== expected_creative[7])
            $fatal(1, "SW[9] did not select and retain the creative checkpoint");
        press(3);
        // Start a one-byte prompt and clear while busy to verify abort.
        SW = 10'h74;
        press(0);
        press(1);
        if (!LEDR[8] || LEDR[9])
            $fatal(1, "Abort test did not reach active inference");
        press(3);
        repeat (40) begin
            @(negedge CLOCK_50);
            if (LEDR[8] || LEDR[9] || dut.prompt_length !== 0 ||
                dut.received !== 0 || dut.story !== '0 || dut.paused)
                $fatal(1, "Clear during inference did not restore clean input mode");
        end
        $display("PASS: KEY[3] aborts busy inference and clears prompt and result");
        $display("PASS: hex and glyph preview, both SW[9] models, prompt+%0d-char marquee, pause, resume, wrap and reset",
                 OUTPUT_CHARS);
        test_passed = 1;
        $finish;
    end

    initial begin
        repeat (2000000) @(negedge CLOCK_50);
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
