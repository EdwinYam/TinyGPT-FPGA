"""Keep a single activation RAM write port in the division-overlap candidate."""
import shutil

from build_kv_schedule import ROOT, replace


def main():
    source = ROOT / "combined32_div_overlap"
    out = ROOT / "combined32_div_overlap_ram"
    text = (source / "rtl/tinygpt_core.sv").read_text()
    text = replace(text, "                act[{2'b0, div_feature}] <= weighted_value;\n", "")
    text = replace(text, "                    act[index[6:0]] <= norm_value;\n", "")
    text = replace(text, "                        UP: act[row[6:0]] <= linear_value;\n", "")
    text = replace(text, """                    if (activation_in < -8192)
                        act[index[6:0]] <= 0;
                    else if (activation_in <= 8192)
                        act[index[6:0]] <= $signed({{16{gelu_word[15]}}, gelu_word});
""", "")
    text = replace(text, "    gemv_mac16 mac (", """    // State writes and divider returns share one physical RAM write port.
    wire act_up_write = state == G_STORE && stage == UP;
    wire act_gelu_write = state == GELU_SAVE && activation_in <= 8192;
    wire [6:0] act_write_index = div_ready ? {2'b0, div_feature} :
                                 act_up_write ? row[6:0] : index[6:0];
    wire signed [31:0] act_gelu_data = activation_in < -8192 ? 32'sd0 :
                                      $signed({{16{gelu_word[15]}}, gelu_word});
    wire signed [31:0] act_write_data = div_ready ? weighted_value :
                                        act_up_write ? linear_value :
                                        state == N_WRITE ? norm_value : act_gelu_data;
    always_ff @(posedge clk) begin
        if (!reset && (div_ready || state == N_WRITE || act_up_write || act_gelu_write))
            act[act_write_index] <= act_write_data;
    end

    gemv_mac16 mac (""")
    shutil.copytree(source, out)
    (out / "rtl/tinygpt_core.sv").write_text(text, encoding="ascii")
    print(out)


if __name__ == "__main__":
    main()
