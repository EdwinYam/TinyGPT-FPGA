"""Process two QK features per issue cycle on the cross-row/divider stack."""
import shutil

from build_crossrow_div_overlap import section
from build_kv_schedule import ROOT, replace


def main():
    source = ROOT / "combined32_crossrow_div_overlap_ram"
    out = ROOT / "combined32_crossrow_div_overlap_ram_qk2"
    core = "rtl/tinygpt_core.sv"
    text = (source / core).read_text()
    text = replace(text, section(text, '    (* ramstyle = "M10K, no_rw_check" *) logic signed [31:0] kv_cache',
                                 "    logic signed [31:0] scores"), """    // Banking K by feature parity supplies two adjacent lanes per read.
    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] k_even [0:1023];
    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] k_odd [0:1023];
    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] v_cache [0:2047];
    logic signed [23:0] k_even_word, k_odd_word, v_word;
""")
    text = replace(text, "state == K_ADD && lane_index != 15", "state == K_ADD && lane_index != 14")
    text = replace(text, "state == K_ADD && lane_index == 15", "state == K_ADD && lane_index == 14")
    text = replace(text, "next_k_lane ? lane_index[3:0] + 4'd1", "next_k_lane ? lane_index[3:0] + 4'd2")
    text = replace(text, "    wire [11:0] cache_address = {state == V_FETCH || state == V_ADD, read_key, head, read_lane};",
                   """    wire [10:0] v_address = {read_key, head, read_lane};
    wire [9:0] k_address = {read_key, head, read_lane[3:1]};""")
    text = replace(text, """    wire signed [47:0] qk_product = $signed(query[feature][23:0]) * $signed(cache_word[23:0]);
    wire signed [47:0] next_dot = attention_sum + qk_product;""", """    wire signed [47:0] qk_even = $signed(query[feature][23:0]) * k_even_word;
    wire signed [47:0] qk_odd = $signed(query[{head, lane_index[3:1], 1'b1}][23:0]) * k_odd_word;
    // Carry-save reduction preserves the original 48-bit modular sum.
    wire [47:0] dot_partial = attention_sum ^ qk_even ^ qk_odd;
    wire [47:0] dot_carry = (attention_sum & qk_even) | (attention_sum & qk_odd) | (qk_even & qk_odd);
    wire signed [47:0] next_dot = dot_partial + {dot_carry[46:0], 1'b0};""")
    text = replace(text, "$signed(cache_word[23:0]) * $signed({1'b0, probability[key_position]})",
                   "v_word * $signed({1'b0, probability[key_position]})")
    text = replace(text, """        cache_word <= kv_cache[cache_address];
        if (!reset && store_valid && stage == QKV && store_row >= 32)
            kv_cache[{store_row[6], position, store_row[4:0]}] <= linear_value;""", """        if (state == K_FETCH || state == K_ADD) begin
            k_even_word <= k_even[k_address];
            k_odd_word <= k_odd[k_address];
        end
        if (state == V_FETCH || state == V_ADD)
            v_word <= v_cache[v_address];
        if (!reset && store_valid && stage == QKV && store_row >= 32) begin
            if (store_row[6])
                v_cache[{position, store_row[4:0]}] <= linear_value[23:0];
            else if (store_row[0])
                k_odd[{position, store_row[4:1]}] <= linear_value[23:0];
            else
                k_even[{position, store_row[4:1]}] <= linear_value[23:0];
        end""")
    k_loop = section(text, "                K_ADD: begin", "                E_FETCH: state")
    faster = replace(k_loop, "if (lane_index == 15)", "if (lane_index == 14)")
    faster = replace(faster, "lane_index <= lane_index + 1'b1;", "lane_index <= lane_index + 5'd2;")
    text = replace(text, k_loop, faster)
    out.mkdir()
    for folder in ("rtl", "inference_rom"):
        shutil.copytree(source / folder, out / folder)
    for suffix in ("qpf", "qsf", "sdc"):
        name = f"tinygpt_de1.{suffix}"
        shutil.copy2(source / name, out / name)
    (out / core).write_text(text, encoding="ascii")
    print(out)


if __name__ == "__main__":
    main()
