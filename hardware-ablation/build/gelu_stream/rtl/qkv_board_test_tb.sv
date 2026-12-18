// qkv_board_test_tb.sv
// EEP 535 Lab 4
// Checks power-up and pushbutton rerun of the QKV board self-test.
`timescale 1ns/1ps
module qkv_board_test_tb;
    bit test_passed = 0;
    logic CLOCK_50 = 0;
    always #10 CLOCK_50 = ~CLOCK_50;

    logic [0:0] KEY = 1;
    wire [9:0] LEDR;
    qkv_board_test dut (.*);

    initial begin
        // Allow the automatic 96-row sweep to finish and check the LED pass status.
        repeat (400) @(negedge CLOCK_50);
        if (LEDR !== 10'h360)
            $fatal(1, "Autostart status %h", LEDR);
        // Assert the active-low reset and allow it to propagate through the synchronizer.
        KEY = 0;
        repeat (8) @(negedge CLOCK_50);
        if (LEDR !== 0)
            $fatal(1, "Reset status %h", LEDR);
        // Release reset and require the complete sweep to pass again.
        KEY = 1;
        repeat (400) @(negedge CLOCK_50);
        if (LEDR !== 10'h360)
            $fatal(1, "Rerun status %h", LEDR);
        $display("PASS: board QKV self-test autostart and KEY[0] rerun");
        test_passed = 1;
        $finish;
    end
endmodule
