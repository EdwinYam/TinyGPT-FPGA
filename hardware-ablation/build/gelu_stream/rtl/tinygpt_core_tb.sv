// tinygpt_core_tb.sv
// EEP 535 Lab 4
// Checks both inference profiles against fixed-point golden continuations.
`timescale 1ns/1ps
module tinygpt_core_tb;
    bit test_passed = 0;
    logic clk = 0;
    always #10 clk = ~clk;
    logic reset, append, start, profile;
    logic [6:0] input_char;
    wire busy, done, char_valid;
    wire [6:0] output_char;
    wire [5:0] prompt_length;
    localparam integer OUTPUT_CHARS = 24;
    logic [OUTPUT_CHARS*8-1:0] general [0:15], creative [0:15];
    tinygpt_core dut (.*);

    task automatic run(input string prompt, input integer which, input bit selected);
        integer count, cycles;
        logic [OUTPUT_CHARS*8-1:0] wanted;
        begin
            // Reset between prompts and select the expected vector for this profile.
            @(negedge clk);
            reset = 1;
            profile = selected;
            wanted = selected ? creative[which] : general[which];
            @(negedge clk);
            reset = 0;
            // Load one ASCII character per clock before issuing start.
            foreach (prompt[i]) begin
                input_char = prompt[i][6:0];
                append = 1;
                @(negedge clk);
            end
            append = 0;
            start = 1;
            @(negedge clk);
            start = 0;
            profile = !selected; // Selection is latched when start is accepted.
            count = 0;
            cycles = 0;
            // Check each valid byte as it arrives and bound the inference wait.
            while (!done && cycles < 1000000) begin
                @(negedge clk);
                cycles++;
                if (char_valid) begin
                    if (output_char !== wanted[(OUTPUT_CHARS-1-count)*8 +: 7])
                        $fatal(1, "prompt=%s character=%0d actual=%h expected=%h cycle=%0d", prompt,
                               count, output_char, wanted[(OUTPUT_CHARS-1-count)*8 +: 7], cycles);
                    count++;
                end
            end
            // Require exactly OUTPUT_CHARS bytes and confirm that completion returns the core to idle.
            if (!done || count != OUTPUT_CHARS || busy)
                $fatal(1, "Incomplete inference for %s", prompt);
            $display("PASS profile=%0d %s, %0d characters, %0d cycles", selected, prompt,
                     OUTPUT_CHARS, cycles);
        end
    endtask

    initial begin
        $readmemh("inference_rom/expected_general.hex", general);
        $readmemh("inference_rom/expected_creative.hex", creative);
        reset = 1;
        append = 0;
        start = 0;
        input_char = 0;
        // Run the same prompts for both profiles, including the 16-character prompt limit.
        for (int selection = 0; selection < 2; selection++) begin
            run("Once", 0, selection[0]);
            run("One day", 1, selection[0]);
            run("The little dog", 2, selection[0]);
            run("Lily found a", 3, selection[0]);
            run("A dragon lost", 4, selection[0]);
            run("In the forest", 5, selection[0]);
            run("AAAAAAAAAAAAAAAA", 6, selection[0]);  // longest accepted prompt (16)
            run("the", 7, selection[0]);
            run("I w", 8, selection[0]);
            run("He i", 9, selection[0]);
            run("The dragon", 10, selection[0]);
            run("A little robot", 11, selection[0]);
            run("The moon", 12, selection[0]);
            run("A fox", 13, selection[0]);
            run("A robot baked", 14, selection[0]);
            run("At night, bats", 15, selection[0]);
        end
        test_passed = 1;
        $finish;
    end
endmodule


