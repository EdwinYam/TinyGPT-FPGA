"""Stack the proven division overlap and single activation write port on cross-row GEMV."""
import shutil

from build_kv_schedule import ROOT, replace


def section(text, first, following):
    start = text.index(first)
    return text[start:text.index(following, start)]


def main():
    source = ROOT / "combined32_crossrow"
    out = ROOT / "combined32_crossrow_div_overlap_ram"
    core = "rtl/tinygpt_core.sv"
    text = (source / core).read_text()
    overlap = (ROOT / "combined32_div_overlap_ram" / core).read_text()

    text = replace(text, "    wire div_ready;\n",
                   section(overlap, "    wire div_ready;", "    wire signed [31:0] weighted_value;"))
    text = replace(text, ".start(state == DIV_START)", ".start(div_start)")
    text = replace(text, "                    UP: act[store_row[6:0]] <= linear_value;\n", "")
    text = replace(text, "                    act[index[6:0]] <= norm_value;\n", "")
    text = replace(text, """                    if (activation_in < -8192)
                        act[index[6:0]] <= 0;
                    else if (activation_in <= 8192)
                        act[index[6:0]] <= $signed({{16{gelu_word[15]}}, gelu_word});
""", "")
    write_port = section(overlap, "    // State writes and divider returns", "    gemv_mac16 mac (")
    write_port = replace(write_port, "state == G_STORE && stage == UP", "store_valid && stage == UP")
    write_port = replace(write_port, "act_up_write ? row[6:0]", "act_up_write ? store_row[6:0]")
    text = replace(text, "    gemv_mac16 mac (", write_port + "    gemv_mac16 mac (")
    text = replace(text, """            char_valid <= 0;
        end else begin
            char_valid <= 0;
""", section(overlap, "            char_valid <= 0;\n            div_busy <= 0;", "            case (state)"))
    text = replace(text, section(text, "                DIV_START:", "                EMIT:"),
                   section(overlap, "                DIV_START:", "                EMIT:"))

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
