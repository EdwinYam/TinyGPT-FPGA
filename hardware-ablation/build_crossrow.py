"""Build the cross-row-only variant from the exact combined32 FPGA sources."""

from pathlib import Path
import shutil

from build_variants import BUILD, replace

BASE = BUILD / 'combined32'
TARGET = BUILD / 'combined32_crossrow'


def rewrite(core):
    core = replace(core, '    logic [2:0] tile;',
                   '    logic [2:0] tile;\n    logic [8:0] next_weight_address;')
    start = core.index('    wire [8:0] weight_address')
    end = core.index('    wire [8:0] coeff_address', start)
    core = core[:start] + """    // Tiles are contiguous across rows. G_FETCH primes the ROM once per projection.
    wire [8:0] weight_address = state == G_FETCH ? weight_base[9:1] : next_weight_address;
""" + core[end:]
    core = replace(core, '    logic signed [55:0] scaled_sum;', """    logic [7:0] mac_row, store_row;
    logic store_valid;
    logic signed [31:0] store_bias;
    logic signed [55:0] scaled_sum;""")
    core = replace(core, '$signed(coefficient[63:32]);', 'store_bias;')
    core = replace(core, '''        if (state == G_STORE && stage == QKV && row >= 32)
            kv_cache[{row[6], position, row[4:0]}] <= linear_value;''',
                   '''        if (!reset && store_valid && stage == QKV && store_row >= 32)
            kv_cache[{store_row[6], position, store_row[4:0]}] <= linear_value;''')
    core = replace(core, '''    always_ff @(posedge clk) begin
        if (reset) begin
            state <= IDLE;''', '''    // A row's coefficient and tag follow its last tile, then its scaled result.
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
            state <= IDLE;''')
    begin = core.index('                G_FETCH: state <= G_SEND;')
    end = core.index('                        index <= 0;\n                        case (stage)', begin)
    core = core[:begin] + """                G_FETCH: begin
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
""" + core[end:]
    core = replace(core, """                            default: state <= IDLE;
                        endcase
                    end
                end
                GELU_FETCH""", """                            default: state <= IDLE;
                        endcase
                end
                GELU_FETCH""")
    core = replace(core, '''            char_valid <= 0;
            case (state)''', '''            char_valid <= 0;
            // Retire in issue order while the following rows use the MAC.
            if (store_valid) begin
                case (stage)
                    QKV: if (store_row < 32) query[store_row[4:0]] <= linear_value;
                    PROJECT, DOWN: hidden[store_row[4:0]] <= hidden[store_row[4:0]] + linear_value;
                    UP: act[store_row[6:0]] <= linear_value;
                    LOGITS: if (linear_value > best_score) begin
                        best_score <= linear_value;
                        best <= store_row[6:0];
                    end
                    default: ;
                endcase
            end
            case (state)''')
    return core


def build():
    TARGET.mkdir(exist_ok=True)
    for subdir in ('rtl', 'inference_rom'):
        shutil.copytree(BASE / subdir, TARGET / subdir, dirs_exist_ok=True)
    for name in ('tinygpt_de1.qpf', 'tinygpt_de1.qsf', 'tinygpt_de1.sdc', 'profile.do'):
        shutil.copy2(BASE / name, TARGET / name)
    src = BASE / 'rtl/tinygpt_core.sv'
    (TARGET / 'rtl/tinygpt_core.sv').write_text(rewrite(src.read_text()), encoding='ascii')


if __name__ == '__main__':
    build()
