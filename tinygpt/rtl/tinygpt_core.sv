// tinygpt_core.sv
// Bo-Wen Chen | EEP 535 Lab 4 | December 2026
// Sequences fixed-point inference and emits one ASCII byte per generation step.
module tinygpt_core #(parameter integer KV_BITS = 32) (
    input logic clk, reset,
    input logic append, start, profile,
    input logic [6:0] input_char,
    output logic busy, done, char_valid,
    output logic [6:0] output_char,
    output logic [5:0] prompt_length
);
    // One controller schedules context reads, projections, attention, and byte emission.
    typedef enum logic [5:0] {
        IDLE, EMB_TOKEN, EMB_POS, EMB_SAVE,
        N_SUM, N_VAR, N_INDEX, N_WAIT, N_MUL, N_WRITE,
        Q_SCAN, Q_PACK, G_FETCH, G_SEND, G_SCALE, G_STORE,
        GELU_FETCH, GELU_SAVE,
        K_FETCH, K_ADD, E_FETCH, E_SAVE,
        V_FETCH, V_ADD, DIV_START, DIV_WAIT, EMIT, KV_PACK
    } state_t;
    state_t state = IDLE;
    typedef enum logic [2:0] {QKV, PROJECT, UP, DOWN, LOGITS} stage_t;
    stage_t stage;
    logic selected_profile;
    logic [6:0] tokens [0:63];
    logic [5:0] position, last_position, key_position;
    logic [5:0] emitted;
    logic [7:0] index, row;
    logic [2:0] tile;
    logic [1:0] norm_stage;
    logic [4:0] lane_index;
    logic head;
    logic [6:0] best;
    logic signed [31:0] best_score;

    logic signed [31:0] hidden [0:31];
    logic signed [31:0] act [0:127];
    logic signed [31:0] query [0:31];
    logic signed [23:0] cache_word;
    logic signed [31:0] scores [0:63], max_score;
    logic [15:0] probability [0:63];
    logic [21:0] probability_sum;
    logic signed [47:0] attention_sum;
    logic [127:0] activation_tiles [0:7];
    logic [127:0] pack_word;

    logic [127:0] weights [0:2047], weight_word;
    logic [63:0] coeffs [0:1023], coefficient;
    logic signed [15:0] embeddings [0:16383], embedding_word, token_word;
    logic [31:0] norms [0:255], norm_word;
    logic [23:0] inv_lut [0:4095], inv_word;
    logic [15:0] exp_lut [0:255], exp_word;
    logic signed [15:0] gelu_lut [0:512], gelu_word;

    logic signed [31:0] sum, mean;
    logic [47:0] variance_sum;
    logic [31:0] max_activation;
    logic [4:0] activation_shift;
    logic [11:0] inv_address;
    logic [9:0] weight_base;
    logic [8:0] coeff_base;
    logic [7:0] row_count, input_count;
    logic [2:0] last_tile;
    wire [4:0] feature = {head, lane_index[3:0]};
    wire [11:0] cache_address = {state == V_FETCH || state == V_ADD, key_position, feature};
    wire [12:0] embed_address = state == EMB_TOKEN
        ? {1'b0, tokens[position], index[4:0]} : 13'd4096 + {position, index[4:0]};
    wire [6:0] norm_address = {norm_stage, index[4:0]};
    wire [9:0] weight_address = weight_base + (stage == DOWN ? {row[6:0], 3'b0} : {row, 1'b0}) + {7'b0, tile};
    wire [8:0] coeff_address = coeff_base + {1'b0, row};

    function automatic [4:0] highest_bit(input logic [31:0] v);
        integer bit_number;
        begin
            highest_bit = 0;
            for (bit_number = 0; bit_number < 32; bit_number++)
                if (v[bit_number]) highest_bit = 5'(bit_number);
        end
    endfunction

    function automatic signed [47:0] round_shift(input logic signed [55:0] value,
                                                input logic [4:0] shift);
        logic signed [55:0] rounded;
        begin
            rounded = value + $signed((56'd1 << shift) >> 1);
            round_shift = 48'(rounded >>> shift);
        end
    endfunction

    wire signed [31:0] centered = hidden[index[4:0]] - mean;
    wire signed [47:0] centered_square = $signed(centered[23:0]) * $signed(centered[23:0]);
    wire [31:0] variance = 32'(variance_sum >> 5) + 32'd10;
    wire [4:0] exponent = highest_bit(variance);
    wire [38:0] fraction_bits = {variance, 7'b0} >> exponent;
    wire signed [55:0] inverse_product = centered * $signed(inv_word);
    logic signed [31:0] normalized;
    wire signed [55:0] gamma_product = normalized * $signed(norm_word[15:0]);
    wire signed [31:0] norm_value = 32'(round_shift(gamma_product, 5'd10)) + $signed({{16{norm_word[31]}}, norm_word[31:16]});

    wire signed [31:0] activation_in = act[index[6:0]];
    wire [31:0] abs_activation = activation_in < 0 ? $unsigned(-activation_in) : $unsigned(activation_in);
    wire [31:0] next_max = abs_activation > max_activation ? abs_activation : max_activation;
    wire [4:0] max_bit = highest_bit(next_max);
    wire signed [47:0] quantized = round_shift({{24{activation_in[31]}}, activation_in}, activation_shift);
    wire [7:0] clamped = quantized < -48'sd127 ? 8'h81 : quantized > 48'sd127 ? 8'h7f : quantized[7:0];
    wire [127:0] packed_tile = {clamped, pack_word[127:8]};
    wire row_valid;
    wire signed [31:0] row_sum;
    logic signed [55:0] scaled_sum;
    wire signed [31:0] linear_value = 32'(round_shift(scaled_sum, 5'd20 - activation_shift)) + $signed(coefficient[63:32]);

    wire signed [31:0] gelu_index = 32'sd256 + ((activation_in + 32'sd16) >>> 5);
    wire [9:0] gelu_address = activation_in < -8192 || activation_in > 8192 ? 10'd256 : gelu_index[9:0];
    wire signed [47:0] qk_product = $signed(query[feature][23:0]) * $signed(cache_word[23:0]);
    wire signed [47:0] next_dot = attention_sum + qk_product;
    wire signed [31:0] score = 32'(next_dot >>> 12);
    wire [32:0] delta = $unsigned($signed({max_score[31], max_score}) -
                              $signed({scores[key_position][31], scores[key_position]}) + 33'sd32);
    wire [7:0] exp_address = delta >= 33'd16384 ? 8'd255 : delta[13:6];
    wire signed [47:0] v_product = $signed(cache_word[23:0]) * $signed({1'b0, probability[key_position]});
    wire div_ready;
    wire signed [31:0] weighted_value;

    wire kv_row = stage == QKV && row >= 32;
    wire kv_block_ready;
    wire kv_pack_last;

    generate if (KV_BITS == 4) begin : compressed_kv
        (* ramstyle = "M10K, no_rw_check" *) logic [68:0] kv_cache [0:255];
        logic [68:0] block_word;
        logic signed [23:0] samples [0:15];
        logic [23:0] peak;
        logic [4:0] shift;
        logic [3:0] pack_index;
        logic [63:0] packed_values;
        logic packed_ready;

        wire signed [23:0] sample = $signed(linear_value[23:0]);
        wire [23:0] magnitude = sample[23] ? -sample : sample;
        wire [23:0] block_peak = magnitude > peak ? magnitude : peak;
        wire signed [24:0] rounding = shift == 0 ? 25'sd0 : 25'sd1 <<< (shift - 1'b1);
        wire signed [24:0] rounded = ($signed({samples[pack_index][23], samples[pack_index]}) +
                                        rounding) >>> shift;
        wire signed [3:0] nibble = rounded > 7 ? 4'sd7 : rounded < -7 ? -4'sd7 : rounded[3:0];
        wire signed [3:0] stored_value = $signed(block_word[4 * lane_index[3:0] +: 4]);
        wire signed [24:0] extended_value = {{21{stored_value[3]}}, stored_value};
        wire signed [24:0] restored = extended_value <<< block_word[68:64];

        // Choose the smallest power-of-two step whose positive range covers the block.
        function automatic [4:0] block_shift(input logic [23:0] maximum);
            block_shift = 0;
            for (int bit_index = 0; bit_index <= 21; bit_index++)
                if (maximum > (24'd7 << bit_index))
                    block_shift = 5'(bit_index + 1);
        endfunction

        assign kv_block_ready = packed_ready;
        assign kv_pack_last = pack_index == 15;
        assign cache_word = restored > 25'sd8388607 ? 24'sh7fffff :
                            restored < -25'sd8388608 ? 24'sh800000 : restored[23:0];

        always_ff @(posedge clk) begin
            block_word <= kv_cache[{cache_address[11:5], head}];
            if (!reset && state == KV_PACK && kv_pack_last)
                kv_cache[{row[6], position, row[4]}] <= {shift, nibble, packed_values[59:0]};
        end

        always_ff @(posedge clk) begin
            if (reset) begin
                peak <= 0;
                packed_ready <= 0;
            end else if (state == G_STORE && kv_row) begin
                packed_ready <= 0;
                if (!packed_ready) begin
                    samples[row[3:0]] <= sample;
                    if (row[3:0] == 15) begin
                        shift <= block_shift(block_peak);
                        pack_index <= 0;
                        peak <= 0;
                    end else
                        peak <= block_peak;
                end
            end else if (state == KV_PACK) begin
                packed_values[4 * pack_index +: 4] <= nibble;
                pack_index <= pack_index + 1'b1;
                packed_ready <= kv_pack_last;
            end
        end
    end else begin : scalar_kv
        (* ramstyle = "M10K, no_rw_check" *) logic signed [KV_BITS-1:0] kv_cache [0:4095];
        logic signed [KV_BITS-1:0] word_read;
        assign kv_block_ready = 1'b1;
        assign kv_pack_last = 1'b0;
        assign cache_word = word_read[23:0];

        always_ff @(posedge clk) begin
            word_read <= kv_cache[cache_address];
            if (state == G_STORE && kv_row)
                kv_cache[{row[6], position, row[4:0]}] <= linear_value[KV_BITS-1:0];
        end
    end

    endgenerate

    initial begin
        $readmemh("inference_rom/weights.hex", weights);
        $readmemh("inference_rom/coefficients.hex", coeffs);
        $readmemh("inference_rom/embedding.hex", embeddings);
        $readmemh("inference_rom/norm.hex", norms);
        $readmemh("inference_rom/inv.hex", inv_lut);
        $readmemh("inference_rom/exp.hex", exp_lut);
        $readmemh("inference_rom/gelu.hex", gelu_lut);
    end

    always_comb begin
        case (stage)
            QKV: begin weight_base = 0; coeff_base = 0; row_count = 96; end
            PROJECT: begin weight_base = 192; coeff_base = 96; row_count = 32; end
            UP: begin weight_base = 256; coeff_base = 128; row_count = 128; end
            DOWN: begin weight_base = 512; coeff_base = 256; row_count = 32; end
            default: begin weight_base = 768; coeff_base = 288; row_count = 128; end
        endcase
        input_count = stage == DOWN ? 8'd128 : 8'd32;
        last_tile = stage == DOWN ? 3'd7 : 3'd1;
    end

    gemv_mac16 mac (
        .clk(clk), .reset(reset), .tile_valid(state == G_SEND), .first_tile(tile == 0),
        .last_tile(tile == last_tile), .lane_mask(16'hffff), .weights(weight_word),
        .activation(activation_tiles[tile]), .row_valid(row_valid), .row_sum(row_sum)
    );

    attention_divider divider (
        .clk(clk), .reset(reset), .start(state == DIV_START), .numerator(attention_sum),
        .denominator(probability_sum), .ready(div_ready), .quotient(weighted_value)
    );

    // Registered ROM and KV reads. Each consumer has an explicit fetch state.
    always_ff @(posedge clk) begin
        weight_word <= weights[{selected_profile, weight_address}];
        coefficient <= coeffs[{selected_profile, coeff_address}];
        embedding_word <= embeddings[{selected_profile, embed_address}];
        norm_word <= norms[{selected_profile, norm_address}];
        inv_word <= inv_lut[inv_address];
        exp_word <= exp_lut[exp_address];
        gelu_word <= gelu_lut[gelu_address];

    end

    always_ff @(posedge clk) begin
        if (reset) begin
            state <= IDLE;
            prompt_length <= 0;
            output_char <= 0;
            busy <= 0;
            done <= 0;
            char_valid <= 0;
        end else begin
            char_valid <= 0;
            case (state)
                IDLE: begin
                    if (append && !done && prompt_length < 16) begin
                        tokens[prompt_length] <= input_char;
                        prompt_length <= prompt_length + 1'b1;
                    end else if (start && !done && prompt_length != 0) begin
                        selected_profile <= profile;
                        position <= 0;
                        last_position <= prompt_length - 1'b1;
                        emitted <= 0;
                        index <= 0;
                        busy <= 1;
                        state <= EMB_TOKEN;
                    end
                end
                EMB_TOKEN: state <= EMB_POS;
                EMB_POS: begin
                    token_word <= embedding_word;
                    state <= EMB_SAVE;
                end
                EMB_SAVE: begin
                    hidden[index[4:0]] <= $signed({{16{token_word[15]}}, token_word}) +
                                          $signed({{16{embedding_word[15]}}, embedding_word});
                    if (index == 31) begin
                        norm_stage <= 0;
                        index <= 0;
                        sum <= 0;
                        state <= N_SUM;
                    end else begin
                        index <= index + 1'b1;
                        state <= EMB_TOKEN;
                    end
                end
                N_SUM: begin
                    sum <= sum + hidden[index[4:0]];
                    if (index == 31) begin
                        mean <= (sum + hidden[index[4:0]]) >>> 5;
                        variance_sum <= 0;
                        index <= 0;
                        state <= N_VAR;
                    end else index <= index + 1'b1;
                end
                N_VAR: begin
                    variance_sum <= variance_sum + $unsigned(centered_square);
                    if (index == 31) begin
                        index <= 0;
                        state <= N_INDEX;
                    end else index <= index + 1'b1;
                end
                N_INDEX: begin
                    inv_address <= {exponent, fraction_bits[6:0]};
                    state <= N_WAIT;
                end
                N_WAIT: state <= N_MUL;
                N_MUL: begin
                    normalized <= 32'(round_shift(inverse_product, 5'd16));
                    state <= N_WRITE;
                end
                N_WRITE: begin
                    act[index[6:0]] <= norm_value;
                    if (index == 31) begin
                        case (norm_stage)
                            0: stage <= QKV;
                            1: stage <= UP;
                            default: stage <= LOGITS;
                        endcase
                        index <= 0;
                        max_activation <= 0;
                        state <= Q_SCAN;
                    end else begin
                        index <= index + 1'b1;
                        state <= N_WAIT;
                    end
                end
                Q_SCAN: begin
                    max_activation <= next_max;
                    if (index == input_count - 1'b1) begin
                        activation_shift <= max_bit > 6 ? max_bit - 5'd6 : 5'd0;
                        index <= 0;
                        pack_word <= 0;
                        state <= Q_PACK;
                    end else index <= index + 1'b1;
                end
                Q_PACK: begin
                    pack_word <= packed_tile;
                    if (index[3:0] == 15)
                        activation_tiles[index[6:4]] <= packed_tile;
                    if (index == input_count - 1'b1) begin
                        row <= 0;
                        tile <= 0;
                        best_score <= 32'sh80000000;
                        best <= 0;
                        state <= G_FETCH;
                    end else index <= index + 1'b1;
                end
                G_FETCH: state <= G_SEND;
                G_SEND: begin
                    if (tile == last_tile)
                        state <= G_SCALE;
                    else begin
                        tile <= tile + 1'b1;
                        state <= G_FETCH;
                    end
                end
                G_SCALE: if (row_valid) begin
                    scaled_sum <= row_sum * $signed(coefficient[23:0]);
                    state <= G_STORE;
                end
                KV_PACK: if (kv_pack_last) state <= G_STORE;
                G_STORE: if (kv_row && row[3:0] == 15 && !kv_block_ready) begin
                    state <= KV_PACK;
                end else begin
                    case (stage)
                        QKV: if (row < 32) query[row[4:0]] <= linear_value;
                        PROJECT, DOWN: hidden[row[4:0]] <= hidden[row[4:0]] + linear_value;
                        UP: act[row[6:0]] <= linear_value;
                        LOGITS: if (linear_value > best_score) begin
                            best_score <= linear_value;
                            best <= row[6:0];
                        end
                        default: ;
                    endcase
                    if (row != row_count - 1'b1) begin
                        row <= row + 1'b1;
                        tile <= 0;
                        state <= G_FETCH;
                    end else begin
                        index <= 0;
                        case (stage)
                            QKV: if (position == last_position) begin
                                head <= 0;
                                lane_index <= 0;
                                key_position <= 0;
                                max_score <= 32'sh80000000;
                                attention_sum <= 0;
                                state <= K_FETCH;
                            end else begin
                                position <= position + 1'b1;
                                state <= EMB_TOKEN;
                            end
                            PROJECT, DOWN: begin
                                norm_stage <= stage == PROJECT ? 2'd1 : 2'd2;
                                sum <= 0;
                                state <= N_SUM;
                            end
                            UP: state <= GELU_FETCH;
                            LOGITS: state <= EMIT;
                            default: state <= IDLE;
                        endcase
                    end
                end
                GELU_FETCH: state <= GELU_SAVE;
                GELU_SAVE: begin
                    if (activation_in < -8192)
                        act[index[6:0]] <= 0;
                    else if (activation_in <= 8192)
                        act[index[6:0]] <= $signed({{16{gelu_word[15]}}, gelu_word});
                    if (index == 127) begin
                        index <= 0;
                        stage <= DOWN;
                        max_activation <= 0;
                        state <= Q_SCAN;
                    end else begin
                        index <= index + 1'b1;
                        state <= GELU_FETCH;
                    end
                end
                K_FETCH: state <= K_ADD;
                K_ADD: begin
                    state <= K_FETCH;
                    if (lane_index == 15) begin
                        scores[key_position] <= score;
                        if (score > max_score) max_score <= score;
                        lane_index <= 0;
                        attention_sum <= 0;
                        if (key_position == last_position) begin
                            key_position <= 0;
                            probability_sum <= 0;
                            state <= E_FETCH;
                        end else key_position <= key_position + 1'b1;
                    end else begin
                        lane_index <= lane_index + 1'b1;
                        attention_sum <= next_dot;
                    end
                end
                E_FETCH: state <= E_SAVE;
                E_SAVE: begin
                    probability[key_position] <= exp_word;
                    probability_sum <= probability_sum + {6'b0, exp_word};
                    if (key_position == last_position) begin
                        key_position <= 0;
                        attention_sum <= 0;
                        state <= V_FETCH;
                    end else begin
                        key_position <= key_position + 1'b1;
                        state <= E_FETCH;
                    end
                end
                V_FETCH: state <= V_ADD;
                V_ADD: begin
                    attention_sum <= attention_sum + v_product;
                    if (key_position == last_position)
                        state <= DIV_START;
                    else begin
                        key_position <= key_position + 1'b1;
                        state <= V_FETCH;
                    end
                end
                DIV_START: state <= DIV_WAIT;
                DIV_WAIT: if (div_ready) begin
                    act[{2'b0, feature}] <= weighted_value;
                    key_position <= 0;
                    attention_sum <= 0;
                    if (lane_index != 15) begin
                        lane_index <= lane_index + 1'b1;
                        state <= V_FETCH;
                    end else if (!head) begin
                        head <= 1;
                        lane_index <= 0;
                        max_score <= 32'sh80000000;
                        state <= K_FETCH;
                    end else begin
                        index <= 0;
                        stage <= PROJECT;
                        max_activation <= 0;
                        state <= Q_SCAN;
                    end
                end
                EMIT: begin
                    output_char <= best;
                    char_valid <= 1;
                    emitted <= emitted + 1'b1;
                    if (emitted == 23) begin
                        state <= IDLE;
                        busy <= 0;
                        done <= 1;
                    end else begin
                        tokens[position + 6'd1] <= best;
                        position <= position + 1'b1;
                        last_position <= position + 1'b1;
                        index <= 0;
                        state <= EMB_TOKEN;
                    end
                end
                default: state <= IDLE;
            endcase
        end
    end
endmodule


