// Active-low gfedcba. Letters are approximate on a seven-segment display.
module ascii_seg7 (
    input logic [6:0] ascii,
    output logic [6:0] hex
);
    wire [6:0] upper = (ascii >= 7'h61 && ascii <= 7'h7a) ? ascii - 7'h20 : ascii;
    wire [6:0] digit_segments;
    seg7 digit(.value(ascii[3:0]), .hex(digit_segments));

    always_comb begin
        case (upper)
            " ": hex = 7'b1111111;
            "A": hex = 7'b0001000;
            "B": hex = 7'b0000011; // b
            "C": hex = 7'b1000110;
            "D": hex = 7'b0100001; // d
            "E": hex = 7'b0000110;
            "F": hex = 7'b0001110;
            "G": hex = 7'b0010000;
            "H": hex = 7'b0001001;
            "I": hex = 7'b1111001;
            "J": hex = 7'b1100001;
            "K": hex = 7'b0001010;
            "L": hex = 7'b1000111;
            "M": hex = 7'b0101010;
            "N": hex = 7'b0101011; // n
            "O": hex = 7'b1000000;
            "P": hex = 7'b0001100;
            "Q": hex = 7'b0011000; // q
            "R": hex = 7'b0101111; // r
            "S": hex = 7'b0010010;
            "T": hex = 7'b0000111; // t
            "U": hex = 7'b1000001;
            "V": hex = 7'b1100011; // v
            "W": hex = 7'b1101010;
            "X": hex = 7'b0001001;
            "Y": hex = 7'b0010001;
            "Z": hex = 7'b0100100;
            "-", "~": hex = 7'b0111111;
            ".", ",", "_": hex = 7'b1110111;
            7'h22, 7'h27: hex = 7'b1011111;
            7'h09, 7'h0a, 7'h0d: hex = 7'b1111111;
            default: hex = (ascii >= "0" && ascii <= "9") ? digit_segments : 7'b0111111;
        endcase
    end
endmodule
