`timescale 1ns/1ps
module qkv_board_test_tb;
    logic CLOCK_50 = 0;
    always #10 CLOCK_50 = ~CLOCK_50;

    logic [0:0] KEY = 1;
    wire [9:0] LEDR;
    qkv_board_test dut (.*);

    initial begin
        repeat (400) @(negedge CLOCK_50);
        if (LEDR !== 10'h360)
            $fatal(1, "Autostart status %h", LEDR);
        KEY = 0;
        repeat (8) @(negedge CLOCK_50);
        if (LEDR !== 0)
            $fatal(1, "Reset status %h", LEDR);
        KEY = 1;
        repeat (400) @(negedge CLOCK_50);
        if (LEDR !== 10'h360)
            $fatal(1, "Rerun status %h", LEDR);
        $display("PASS: board QKV self-test autostart and KEY[0] rerun");
        $finish;
    end
endmodule
