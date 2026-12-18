"""Overlap exact attention division and the next V accumulation on combined32."""
import shutil

from build_kv_schedule import ANCHOR, ROOT, replace


def main():
    out = ROOT / "combined32_div_overlap"
    text = (ANCHOR / "rtl/tinygpt_core.sv").read_text()
    text = replace(text, "    wire div_ready;", """    wire div_ready;
    logic div_busy;
    logic [4:0] div_feature;
    // The divider takes a snapshot of its numerator on launch.
    wire div_start = state == DIV_START && (!div_busy || div_ready);""")
    text = replace(text, ".start(state == DIV_START)", ".start(div_start)")
    text = replace(text, """            char_valid <= 0;
        end else begin
            char_valid <= 0;
            case (state)""", """            char_valid <= 0;
            div_busy <= 0;
            div_feature <= 0;
        end else begin
            char_valid <= 0;
            if (div_ready) begin
                act[{2'b0, div_feature}] <= weighted_value;
                div_busy <= 0;
            end
            if (div_start) begin
                div_feature <= feature;
                div_busy <= 1;
            end
            case (state)""")
    text = replace(text, """                DIV_START: state <= DIV_WAIT;
                DIV_WAIT: if (div_ready) begin
                    act[{2'b0, feature}] <= weighted_value;
                    key_position <= 0;
                    attention_sum <= 0;
                    if (lane_index != 15) begin
                        lane_index <= lane_index + 1'b1;
                        state <= V_FETCH;
                    end else if (!head) begin""", """                DIV_START: if (div_start) begin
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
                    if (!head) begin""")
    out.mkdir()
    for folder in ("rtl", "inference_rom"):
        shutil.copytree(ANCHOR / folder, out / folder)
    for suffix in ("qpf", "qsf", "sdc"):
        name = f"tinygpt_de1.{suffix}"
        shutil.copy2(ANCHOR / name, out / name)
    (out / "rtl/tinygpt_core.sv").write_text(text, encoding="ascii")
    print(out)


if __name__ == "__main__":
    main()
