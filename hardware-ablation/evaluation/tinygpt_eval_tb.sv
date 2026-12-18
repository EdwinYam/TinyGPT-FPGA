// Stable evaluation interface: count cycles at the core's public ports.
`timescale 1ns/1ps
module tinygpt_eval_tb;
    bit clk = 0;
    always #10 clk = ~clk;
    logic reset, append, start, profile;
    logic [6:0] input_char;
    wire busy, done, char_valid;
    wire [6:0] output_char;
    wire [5:0] prompt_length;
    bit test_passed = 0;
    localparam int OUTPUT_CHARS = 24;

    tinygpt_core dut (.*);

    function automatic int nibble(input byte digit);
        if (digit >= "0" && digit <= "9") return int'(digit) - int'("0");
        if (digit >= "a" && digit <= "f") return int'(digit) - int'("a") + 10;
        $fatal(1, "Invalid hex digit %c", digit);
        return 0;
    endfunction

    task automatic run(input int id, input string hex_prompt, input int selected,
                       input logic [OUTPUT_CHARS*8-1:0] expected);
        int count, elapsed, first_cycle, last_cycle, length;
        length = hex_prompt.len()/2;
        @(negedge clk);
        reset = 1;
        profile = selected[0];
        @(negedge clk);
        reset = 0;
        for (int i = 0; i < hex_prompt.len(); i += 2) begin
            input_char = 7'(16*nibble(hex_prompt[i]) + nibble(hex_prompt[i+1]));
            append = 1;
            @(negedge clk);
        end
        if (prompt_length != length) $fatal(1, "Request %0d prompt length mismatch", id);
        append = 0;
        start = 1;
        @(negedge clk);
        start = 0;
        if (!busy || done) $fatal(1, "Request %0d was not accepted", id);
        profile = !selected[0];
        count = 0;
        elapsed = 0;
        first_cycle = 0;
        last_cycle = 0;
        while (!done && elapsed < 1000000) begin
            @(negedge clk);
            elapsed++;
            if (char_valid) begin
                if (count >= OUTPUT_CHARS ||
                    output_char !== expected[(OUTPUT_CHARS-1-count)*8 +: 7])
                    $fatal(1, "Request %0d golden output mismatch at token %0d", id, count+1);
                count++;
                if (count == 1) first_cycle = elapsed;
                $display("EVAL_TOKEN,%0d,%0d,%0d,%0d", id, count, length+count-1, elapsed-last_cycle);
                last_cycle = elapsed;
            end
        end
        if (!done || busy || count != OUTPUT_CHARS)
            $fatal(1, "Request %0d incomplete", id);
        $display("EVAL_REQUEST,%0d,%0d,%s,%0d,%0d,%0d", id, selected, hex_prompt,
                 first_cycle, last_cycle, elapsed);
    endtask

    initial begin
        reg [8*256-1:0] line;
        string hex_prompt;
        logic [OUTPUT_CHARS*8-1:0] expected;
        int fd, id, selected, tested;
        reset = 1;
        append = 0;
        start = 0;
        input_char = 0;
        fd = $fopen("eval-vectors.txt", "r");
        if (!fd) $fatal(1, "Missing evaluation fixture");
        id = 0;
        tested = 0;
        while ($fgets(line, fd)) begin
            if ($sscanf(line, "%s %h %d", hex_prompt, expected, selected) != 3)
                $fatal(1, "Invalid fixture row %0d", id);
            if (!$test$plusargs("once") || (hex_prompt == "4f6e6365" && selected == 0)) begin
                run(id, hex_prompt, selected, expected);
                tested++;
            end
            id++;
        end
        $fclose(fd);
        if (id != 32 || tested != ($test$plusargs("once") ? 1 : 32))
            $fatal(1, "Wrong evaluation coverage: %0d fixture rows, %0d requests", id, tested);
        test_passed = 1;
        $finish;
    end
endmodule
