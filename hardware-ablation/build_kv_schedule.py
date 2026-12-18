"""Build lossless KV read-schedule ablations from the frozen combined32 anchor."""
import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "build"
ANCHOR = ROOT / "combined32"


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Expected one anchor match for {old!r}")
    return text.replace(old, new)


def build(reorder_values, name=None):
    name = name or ("combined32_kv_packed_kv" if reorder_values else "combined32_kv_packed_k")
    out = ROOT / name
    text = (ANCHOR / "rtl/tinygpt_core.sv").read_text()
    text = replace(text, '    (* ramstyle = "M10K, no_rw_check" *) logic signed [31:0] kv_cache [0:4095];\n'
                         '    logic signed [31:0] cache_word;', """    // Per-feature banks accept the existing scalar projection writes.
    // A registered row supplies all features for one token/head.
    wire signed [23:0] block_word [0:15];
    wire signed [23:0] cache_word = block_word[lane_index[3:0]];""")
    first = text.index("    wire next_k_lane")
    end = text.index("    wire [12:0] embed_address", first)
    v_port = """    wire v_read = state == V_FETCH || (state == V_ADD && lane_index == 15 &&
                                            key_position != last_position);
    wire [5:0] v_key = key_position + 6'(state == V_ADD);""" if reorder_values else """    wire v_read = state == V_FETCH || (state == V_ADD && key_position != last_position);
    wire [5:0] v_key = key_position + 6'(state == V_ADD);"""
    text = text[:first] + """    wire k_read = state == K_FETCH || (state == K_ADD && lane_index == 15 &&
                                            key_position != last_position);
    wire [5:0] k_key = key_position + 6'(state == K_ADD);
""" + v_port + """
    wire [7:0] cache_address = {v_read, v_read ? v_key : k_key, head};
""" + text[end:]
    text = replace(text, """        cache_word <= kv_cache[cache_address];
        if (state == G_STORE && stage == QKV && row >= 32)
            kv_cache[{row[6], position, row[4:0]}] <= linear_value;""", "")
    insert = text.index("    initial begin")
    text = text[:insert] + """    genvar lane;
    generate
        for (lane = 0; lane < 16; lane++) begin : kv_lane
            (* ramstyle = "M10K, no_rw_check" *) logic [23:0] ram [0:255];
            logic [23:0] read_word;
            assign block_word[lane] = read_word;
            always_ff @(posedge clk) begin
                if (k_read || v_read)
                    read_word <= ram[cache_address];
                if (state == G_STORE && stage == QKV && row >= 32 && row[3:0] == 4'(lane))
                    ram[{row[6], position, row[4]}] <= linear_value[23:0];
            end
        end
    endgenerate

""" + text[insert:]
    if reorder_values:
        text = replace(text, "    logic signed [47:0] attention_sum;",
                       "    logic signed [47:0] attention_sum;\n    logic signed [47:0] v_sums [0:15];")
        text = replace(text, ".numerator(attention_sum)", ".numerator(v_sums[lane_index[3:0]])")
        start = text.index("                V_ADD: begin")
        stop = text.index("                DIV_START:", start)
        text = text[:start] + """                V_ADD: begin
                    // Maintain the original token order within each feature's sum.
                    v_sums[lane_index[3:0]] <= key_position == 0 ? v_product :
                                                   v_sums[lane_index[3:0]] + v_product;
                    if (lane_index != 15)
                        lane_index <= lane_index + 1'b1;
                    else begin
                        lane_index <= 0;
                        if (key_position == last_position)
                            state <= DIV_START;
                        else
                            key_position <= key_position + 1'b1;
                    end
                end
""" + text[stop:]
        text = replace(text, """                        lane_index <= lane_index + 1'b1;
                        state <= V_FETCH;""", """                        lane_index <= lane_index + 1'b1;
                        state <= DIV_START;""")
    out.mkdir()
    for folder in ("rtl", "inference_rom"):
        shutil.copytree(ANCHOR / folder, out / folder)
    for ext in ("qpf", "qsf", "sdc"):
        name = f"tinygpt_de1.{ext}"
        shutil.copy2(ANCHOR / name, out / name)
    (out / "rtl/tinygpt_core.sv").write_text(text, encoding="ascii")
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("schedule", choices=("k", "kv"))
    parser.add_argument("--name")
    args = parser.parse_args()
    build(args.schedule == "kv", args.name)
