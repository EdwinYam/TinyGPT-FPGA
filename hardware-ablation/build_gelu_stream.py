"""Overlap GELU lookup and commit, retaining a registered peak sample."""
import shutil
from build_kv_schedule import ROOT, replace
from build_gelu_peak import NAME as BASE

NAME = "gelu_stream"
CLAIM = "Prime once and overlap the 128 GELU writes with LUT reads. Save exactly 127 more cycles per output byte without changing v1 outputs or missing 50 MHz."


def build():
    src, dst = ROOT / BASE, ROOT / NAME
    core = "rtl/tinygpt_core.sv"
    rtl = (src / core).read_text()
    rtl = replace(rtl, "state == GELU_FETCH ||", "state == GELU_SAVE ||")
    rtl = replace(rtl, "    wire act_gelu_write = state == GELU_SAVE && activation_in <= 8192;", """    logic signed [31:0] gelu_input;
    logic [6:0] gelu_dest;
    wire act_gelu_write = state == GELU_SAVE && gelu_input <= 8192;""")
    rtl = replace(rtl, "store_row[6:0] : index[6:0];", "store_row[6:0] : act_gelu_write ? gelu_dest : index[6:0];")
    rtl = replace(rtl, "act_gelu_data = activation_in", "act_gelu_data = gelu_input")
    rtl = replace(rtl, "        gelu_word <= gelu_lut[gelu_address];", """        gelu_word <= gelu_lut[gelu_address];
        gelu_input <= activation_in;
        gelu_dest <= index[6:0];""")
    start = rtl.index("                GELU_FETCH: begin")
    end = rtl.index("                K_FETCH:", start)
    rtl = rtl[:start] + """                GELU_FETCH: begin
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
""" + rtl[end:]
    dst.mkdir()
    for folder in ("rtl", "inference_rom"):
        shutil.copytree(src / folder, dst / folder)
    for ext in ("qpf", "qsf", "sdc"):
        shutil.copy2(src / f"tinygpt_de1.{ext}", dst)
    (dst / core).write_text(rtl, encoding="ascii")


if __name__ == "__main__":
    build()
