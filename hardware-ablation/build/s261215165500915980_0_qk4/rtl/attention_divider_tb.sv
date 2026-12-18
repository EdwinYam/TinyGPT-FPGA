`timescale 1ns/1ps
// Check signed division, truncation, and the 48-cycle ready pulse.
module attention_divider_tb;
    bit clk = 0;
    bit reset = 1;
    bit start = 0;
    bit test_passed = 0;
    logic signed [47:0] numerator;
    logic [21:0] denominator;
    wire ready;
    wire signed [31:0] quotient;

    always #10 clk = ~clk;
    attention_divider dut (.*);

    task automatic check(input logic signed [47:0] n,
                         input logic [21:0] d,
                         input logic signed [31:0] expected);
        @(negedge clk);
        numerator = n;
        denominator = d;
        start = 1;
        @(negedge clk);
        start = 0;
        for (int cycle = 1; cycle < 48; cycle++) begin
            @(negedge clk);
            if (ready !== 0) $fatal(1, "Early ready at cycle %0d", cycle);
        end
        @(negedge clk);
        if (ready !== 1 || quotient !== expected)
            $fatal(1, "%0d / %0d: got %0d, expected %0d", n, d, quotient, expected);
        @(negedge clk);
        if (ready !== 0) $fatal(1, "Expected one-cycle ready pulse");
    endtask

    initial begin
        @(negedge clk);
        reset = 0;
        check(147, 2, 73);
        check(-147, 2, -73);
        check(3, 8, 0);
        $display("PASS: signed divider quotient, truncation, and 48-cycle ready");
        test_passed = 1;
        $finish;
    end
endmodule