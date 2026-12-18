// attention_divider.sv
// Bo-Wen Chen | EEP 535 Lab 4 | December 2026
// Performs the iterative division used to normalize attention outputs.
module attention_divider (
    input logic clk, reset, start,
    input logic signed [47:0] numerator,
    input logic [21:0] denominator,
    output logic ready,
    output logic signed [31:0] quotient
);
    logic [5:0] remaining;
    logic negative;
    logic [47:0] bits;
    logic [21:0] remainder, divisor;
    wire [22:0] trial = {remainder, bits[47]};
    wire take = trial >= {1'b0, divisor};
    wire [22:0] reduced = take ? trial - {1'b0, divisor} : trial;
    wire [22:0] second_trial = {reduced[21:0], bits[46]};
    wire second_take = second_trial >= {1'b0, divisor};
    wire [22:0] second_reduced = second_take ? second_trial - {1'b0, divisor} : second_trial;
    wire [47:0] next_bits = {bits[45:0], take, second_take};

    // Advance the quotient state on each clock until the ready pulse.
    always_ff @(posedge clk) begin
        if (reset) begin
            remaining <= 0;
            ready <= 0;
            quotient <= 0;
        end else begin
            ready <= 0;
            if (start) begin
                remaining <= 24;
                negative <= numerator < 0;
                bits <= numerator < 0 ? -numerator : numerator;
                divisor <= denominator;
                remainder <= 0;
            end else if (remaining != 0) begin
                remaining <= remaining - 1'b1;
                remainder <= second_reduced[21:0];
                bits <= next_bits;
                if (remaining == 1) begin
                    quotient <= negative ? -$signed(next_bits[31:0]) : $signed(next_bits[31:0]);
                    ready <= 1;
                end
            end
        end
    end
endmodule
