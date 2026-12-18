// tinygpt_core.sv
// Bo-Wen Chen | EEP 535 Lab 4 | December 2026
// Sequences fixed-point inference and emits one ASCII byte per generation step.
module tinygpt_core (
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
        V_FETCH, V_ADD, DIV_START, DIV_WAIT, EMIT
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
    logic [8:0] next_weight_address;
    logic [1:0] norm_stage;
    logic [4:0] lane_index;
    logic head;
    logic [6:0] best;
    logic signed [31:0] best_score;

    logic signed [31:0] hidden [0:31];
    logic signed [31:0] act [0:127];
    logic signed [31:0] query [0:31];
    // Banking K by feature parity supplies two adjacent lanes per read.
    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] k_bank_0 [0:511];
    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] k_bank_1 [0:511];
    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] k_bank_2 [0:511];
    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] k_bank_3 [0:511];
    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] v_bank_0 [0:511];
    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] v_bank_1 [0:511];
    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] v_bank_2 [0:511];
    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] v_bank_3 [0:511];
    logic signed [23:0] k_word_0, k_word_1, k_word_2, k_word_3;
    logic signed [23:0] v_word_0;
    logic [15:0] v_weight_0;
    logic v_valid_0;
    logic signed [23:0] v_word_1;
    logic [15:0] v_weight_1;
    logic v_valid_1;
    logic signed [23:0] v_word_2;
    logic [15:0] v_weight_2;
    logic v_valid_2;
    logic signed [23:0] v_word_3;
    logic [15:0] v_weight_3;
    logic v_valid_3;
    logic signed [31:0] scores [0:63], max_score;
    logic [15:0] probability [0:63];
    logic [21:0] probability_sum;
    logic signed [47:0] attention_sum;
    logic [255:0] activation_tiles [0:3];
    logic [255:0] pack_word;

    logic [255:0] weights [0:1023], weight_word;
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
    wire next_k_lane = state == K_ADD && lane_index != 12;
    wire next_k_key = state == K_ADD && lane_index == 12 && key_position != last_position;
    // Advance by one bank group. K addresses continue to count individual keys.
    wire v_last = key_position[5:2] == last_position[5:2];
    wire [3:0] v_group = key_position[5:2] + (state == V_ADD && !v_last);
    wire [3:0] read_lane = next_k_lane ? lane_index[3:0] + 4'd4 :
                           next_k_key ? 4'd0 : lane_index[3:0];
    wire [5:0] read_key = key_position + 6'(next_k_key);
    wire [8:0] v_address = {v_group, head, read_lane};
    wire [8:0] k_address = {read_key, head, read_lane[3:2]};
    wire [12:0] embed_address = state == EMB_TOKEN
        ? {1'b0, tokens[position], index[4:0]} : 13'd4096 + {position, index[4:0]};
    wire [6:0] norm_address = {norm_stage, index[4:0]};
    // Tiles are contiguous across rows. G_FETCH primes the ROM once per projection.
    wire [8:0] weight_address = state == G_FETCH ? weight_base[9:1] : next_weight_address;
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
    logic signed [31:0] written_sample;
    // These projections receive freshly normalized activations. Only PROJECT
    // still discovers its peak via the original RAM scan.
    wire fused_scan = stage == QKV || stage == UP || stage == LOGITS || stage == DOWN;
    wire use_written_sample = state == N_WAIT || state == GELU_SAVE || (state == Q_SCAN && fused_scan);
    wire signed [31:0] peak_sample = use_written_sample ? written_sample : activation_in;
    wire [31:0] abs_activation = peak_sample < 0 ? $unsigned(-peak_sample) : $unsigned(peak_sample);
    wire [31:0] next_max = abs_activation > max_activation ? abs_activation : max_activation;
    wire [4:0] max_bit = highest_bit(next_max);
    wire signed [47:0] quantized = round_shift({{24{activation_in[31]}}, activation_in}, activation_shift);
    wire [7:0] clamped = quantized < -48'sd127 ? 8'h81 : quantized > 48'sd127 ? 8'h7f : quantized[7:0];
    wire [255:0] packed_tile = {clamped, pack_word[255:8]};
    wire row_valid;
    wire signed [31:0] row_sum;
    logic [7:0] mac_row, store_row;
    logic store_valid;
    logic signed [31:0] store_bias;
    logic signed [55:0] scaled_sum;
    wire signed [31:0] linear_value = 32'(round_shift(scaled_sum, 5'd20 - activation_shift)) + store_bias;

    wire signed [31:0] gelu_index = 32'sd256 + ((activation_in + 32'sd16) >>> 5);
    wire [9:0] gelu_address = activation_in < -8192 || activation_in > 8192 ? 10'd256 : gelu_index[9:0];
    wire signed [47:0] qk_0 = $signed(query[{head, lane_index[3:2], 2'd0}][23:0]) * k_word_0;
    wire signed [47:0] qk_1 = $signed(query[{head, lane_index[3:2], 2'd1}][23:0]) * k_word_1;
    wire signed [47:0] qk_2 = $signed(query[{head, lane_index[3:2], 2'd2}][23:0]) * k_word_2;
    wire signed [47:0] qk_3 = $signed(query[{head, lane_index[3:2], 2'd3}][23:0]) * k_word_3;
    // Keep the feedback path to a single carry propagation.
    wire [47:0] ks0 = qk_0 ^ qk_1 ^ qk_2;
    wire [47:0] kc0 = ((qk_0 & qk_1) | (qk_0 & qk_2) | (qk_1 & qk_2)) << 1;
    wire [47:0] ks1 = ks0 ^ kc0 ^ qk_3;
    wire [47:0] kc1 = ((ks0 & kc0) | (ks0 & qk_3) | (kc0 & qk_3)) << 1;
    wire [47:0] ks2 = ks1 ^ kc1 ^ attention_sum;
    wire [47:0] kc2 = ((ks1 & kc1) | (ks1 & attention_sum) | (kc1 & attention_sum)) << 1;
    wire signed [47:0] next_dot = ks2 + kc2;
    wire signed [31:0] score = 32'(next_dot >>> 12);
    wire [32:0] delta = $unsigned($signed({max_score[31], max_score}) -
                              $signed({scores[key_position][31], scores[key_position]}) + 33'sd32);
    wire [7:0] exp_address = delta >= 33'd16384 ? 8'd255 : delta[13:6];
    wire signed [47:0] v_mul_0 = !v_valid_0 ? 48'sd0 : v_word_0 * $signed({1'b0, v_weight_0});
    wire signed [47:0] v_mul_1 = !v_valid_1 ? 48'sd0 : v_word_1 * $signed({1'b0, v_weight_1});
    wire signed [47:0] v_mul_2 = !v_valid_2 ? 48'sd0 : v_word_2 * $signed({1'b0, v_weight_2});
    wire signed [47:0] v_mul_3 = !v_valid_3 ? 48'sd0 : v_word_3 * $signed({1'b0, v_weight_3});
    wire [47:0] v_s0 = attention_sum ^ v_mul_0 ^ v_mul_1;
    wire [47:0] v_c0 = ((attention_sum & v_mul_0) | (attention_sum & v_mul_1) | (v_mul_0 & v_mul_1)) << 1;
    wire [47:0] v_s1 = v_mul_2 ^ v_mul_3 ^ v_s0;
    wire [47:0] v_c1 = ((v_mul_2 & v_mul_3) | (v_mul_2 & v_s0) | (v_mul_3 & v_s0)) << 1;
    wire [47:0] v_s2 = v_c0 ^ v_s1 ^ v_c1;
    wire [47:0] v_c2 = ((v_c0 & v_s1) | (v_c0 & v_c1) | (v_s1 & v_c1)) << 1;
    wire div_ready;
    logic div_busy;
    logic [4:0] div_feature;
    // The divider takes a snapshot of its numerator on launch.
    wire div_start = state == DIV_START && (!div_busy || div_ready);
    wire signed [31:0] weighted_value;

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
        last_tile = stage == DOWN ? 3'd3 : 3'd0;
    end

    // State writes and divider returns share one physical RAM write port.
    wire act_up_write = store_valid && stage == UP;
    logic signed [31:0] gelu_input;
    logic [6:0] gelu_dest;
    wire act_gelu_write = state == GELU_SAVE && gelu_input <= 8192;
    wire [6:0] act_write_index = div_ready ? {2'b0, div_feature} :
                                 act_up_write ? store_row[6:0] : act_gelu_write ? gelu_dest : index[6:0];
    wire signed [31:0] act_gelu_data = gelu_input < -8192 ? 32'sd0 :
                                      $signed({{16{gelu_word[15]}}, gelu_word});
    wire signed [31:0] act_write_data = div_ready ? weighted_value :
                                        act_up_write ? linear_value :
                                        state == N_WRITE ? norm_value : act_gelu_data;
    always_ff @(posedge clk) begin
        if (!reset && (div_ready || state == N_WRITE || act_up_write || act_gelu_write))
            act[act_write_index] <= act_write_data;
    end

    gemv_mac16 mac (
        .clk(clk), .reset(reset), .tile_valid(state == G_SEND), .first_tile(tile == 0),
        .last_tile(tile == last_tile), .lane_mask(32'hffffffff), .weights(weight_word),
        .activation(activation_tiles[tile[1:0]]), .row_valid(row_valid), .row_sum(row_sum)
    );

    attention_divider divider (
        .clk(clk), .reset(reset), .start(div_start), .numerator(attention_sum),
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
        gelu_input <= activation_in;
        gelu_dest <= index[6:0];
        if (state == K_FETCH || state == K_ADD) begin
            k_word_0 <= k_bank_0[k_address];
            k_word_1 <= k_bank_1[k_address];
            k_word_2 <= k_bank_2[k_address];
            k_word_3 <= k_bank_3[k_address];
        end
        if (state == V_FETCH || state == V_ADD) begin
            v_word_0 <= v_bank_0[v_address];
            v_valid_0 <= {v_group, 2'd0} <= last_position;
            v_weight_0 <= probability[{v_group, 2'd0}];
            v_word_1 <= v_bank_1[v_address];
            v_valid_1 <= {v_group, 2'd1} <= last_position;
            v_weight_1 <= probability[{v_group, 2'd1}];
            v_word_2 <= v_bank_2[v_address];
            v_valid_2 <= {v_group, 2'd2} <= last_position;
            v_weight_2 <= probability[{v_group, 2'd2}];
            v_word_3 <= v_bank_3[v_address];
            v_valid_3 <= {v_group, 2'd3} <= last_position;
            v_weight_3 <= probability[{v_group, 2'd3}];
        end
        if (!reset && store_valid && stage == QKV && store_row >= 32) begin
            if (store_row[6]) begin
                case (position[1:0])
                2'd0: v_bank_0[{position[5:2], store_row[4:0]}] <= linear_value[23:0];
                2'd1: v_bank_1[{position[5:2], store_row[4:0]}] <= linear_value[23:0];
                2'd2: v_bank_2[{position[5:2], store_row[4:0]}] <= linear_value[23:0];
                2'd3: v_bank_3[{position[5:2], store_row[4:0]}] <= linear_value[23:0];
                endcase
            end
            else begin
                case (store_row[1:0])
                    2'd0: k_bank_0[{position, store_row[4:2]}] <= linear_value[23:0];
                    2'd1: k_bank_1[{position, store_row[4:2]}] <= linear_value[23:0];
                    2'd2: k_bank_2[{position, store_row[4:2]}] <= linear_value[23:0];
                    2'd3: k_bank_3[{position, store_row[4:2]}] <= linear_value[23:0];
                endcase
            end
        end

    end

    // A row's coefficient and tag follow its last tile, then its scaled result.
    always_ff @(posedge clk) begin
        if (reset) begin
            store_valid <= 0;
        end else begin
            if (state == G_SEND && tile == last_tile)
                mac_row <= row;
            store_valid <= row_valid;
            if (row_valid) begin
                scaled_sum <= row_sum * $signed(coefficient[23:0]);
                store_bias <= $signed(coefficient[63:32]);
                store_row <= mac_row;
            end
        end
    end

    always_ff @(posedge clk) begin
        if (reset) begin
            state <= IDLE;
            prompt_length <= 0;
            output_char <= 0;
            busy <= 0;
            done <= 0;
            char_valid <= 0;
            div_busy <= 0;
            div_feature <= 0;
        end else begin
            char_valid <= 0;
            if (div_ready) begin
                div_busy <= 0;
            end
            if (div_start) begin
                div_feature <= feature;
                div_busy <= 1;
            end
            // Retire in issue order while the following rows use the MAC.
            if (store_valid) begin
                case (stage)
                    QKV: if (store_row < 32) query[store_row[4:0]] <= linear_value;
                    PROJECT, DOWN: hidden[store_row[4:0]] <= hidden[store_row[4:0]] + linear_value;
                    LOGITS: if (linear_value > best_score) begin
                        best_score <= linear_value;
                        best <= store_row[6:0];
                    end
                    default: ;
                endcase
            end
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
                    max_activation <= 0;
                    state <= N_WAIT;
                end
                N_WAIT: begin
                    // The previous normalized value is already registered.
                    if (index != 0)
                        max_activation <= next_max;
                    state <= N_MUL;
                end
                N_MUL: begin
                    normalized <= 32'(round_shift(inverse_product, 5'd16));
                    state <= N_WRITE;
                end
                N_WRITE: begin
                    written_sample <= norm_value;
                    if (index == 31) begin
                        case (norm_stage)
                            0: stage <= QKV;
                            1: stage <= UP;
                            default: stage <= LOGITS;
                        endcase
                        index <= 0;
                        state <= Q_SCAN;
                    end else begin
                        index <= index + 1'b1;
                        state <= N_WAIT;
                    end
                end
                Q_SCAN: begin
                    max_activation <= next_max;
                    if (fused_scan || index == input_count - 1'b1) begin
                        activation_shift <= max_bit > 6 ? max_bit - 5'd6 : 5'd0;
                        index <= 0;
                        pack_word <= 0;
                        state <= Q_PACK;
                    end else index <= index + 1'b1;
                end
                Q_PACK: begin
                    pack_word <= packed_tile;
                    if (index[4:0] == 31)
                        activation_tiles[index[6:5]] <= packed_tile;
                    if (index == input_count - 1'b1) begin
                        row <= 0;
                        tile <= 0;
                        best_score <= 32'sh80000000;
                        best <= 0;
                        state <= G_FETCH;
                    end else index <= index + 1'b1;
                end
                G_FETCH: begin
                    next_weight_address <= weight_base[9:1] + 9'd1;
                    state <= G_SEND;
                end
                G_SEND: begin
                    next_weight_address <= next_weight_address + 9'd1;
                    if (tile == last_tile) begin
                        if (row == row_count - 1'b1)
                            state <= G_SCALE;
                        else begin
                            row <= row + 1'b1;
                            tile <= 0;
                        end
                    end else
                        tile <= tile + 1'b1;
                end
                G_SCALE: if (row_valid) state <= G_STORE;
                G_STORE: if (store_valid) begin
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
                GELU_FETCH: begin
                    index <= 1;
                    max_activation <= 0;
                    state <= GELU_SAVE;
                end
                GELU_SAVE: begin
                    // LUT output, bypass value and address all lag index by one.
                    written_sample <= act_gelu_write ? act_gelu_data : gelu_input;
                    if (index != 1)
                        max_activation <= next_max;
                    if (index == 128) begin
                        index <= 0;
                        stage <= DOWN;
                        state <= Q_SCAN;
                    end else index <= index + 1'b1;
                end
                K_FETCH: state <= K_ADD;
                K_ADD: begin
                    state <= K_ADD;
                    if (lane_index == 12) begin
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
                        lane_index <= lane_index + 5'd4;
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
                    attention_sum <= v_s2 + v_c2;
                    if (v_last)
                        state <= DIV_START;
                    else begin
                        key_position <= key_position + 6'd4;
                        state <= V_ADD;
                    end
                end
                DIV_START: if (div_start) begin
                    // Continue on the next feature while the divider owns this sum.
                    if (lane_index != 15) begin
                        key_position <= 0;
                        attention_sum <= 0;
                        lane_index <= lane_index + 1'b1;
                        state <= V_FETCH;
                    end else begin
                        state <= DIV_WAIT;
                    end
                end
                DIV_WAIT: if (div_ready) begin
                    // Drain this head before reusing probability_sum and act.
                    key_position <= 0;
                    attention_sum <= 0;
                    if (!head) begin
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


