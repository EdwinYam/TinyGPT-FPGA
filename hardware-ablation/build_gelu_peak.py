"""Accumulate the exact post-GELU sample with the existing norm comparator."""
import shutil
from build_kv_schedule import ROOT, replace

BASE = "combined32_crossrow_div_overlap_ram_qk2_norm_peak"
NAME = "norm_gelu_peak"
CLAIM = "Replace 128 DOWN peak reads with one drain, saving 127 cycles per emitted byte including first, preserving all v1 bytes at 50 MHz."


def build():
    src, dst = ROOT / BASE, ROOT / NAME
    core = "rtl/tinygpt_core.sv"
    rtl = (src / core).read_text()
    rtl = replace(rtl, "PROJECT and DOWN", "Only PROJECT")
    rtl = replace(rtl, "still discover their peak", "still discovers its peak")
    rtl = replace(rtl, "stage == UP || stage == LOGITS;", "stage == UP || stage == LOGITS || stage == DOWN;")
    rtl = replace(rtl, "state == N_WAIT ||", "state == N_WAIT || state == GELU_FETCH ||")
    rtl = replace(rtl, "                GELU_FETCH: state <= GELU_SAVE;", """                GELU_FETCH: begin
                    // Consume the prior sample while the LUT reads the next.
                    max_activation <= index == 0 ? 32'd0 : next_max;
                    state <= GELU_SAVE;
                end""")
    rtl = replace(rtl, "                GELU_SAVE: begin", """                GELU_SAVE: begin
                    // Above +8192 RAM retains the unmodified UP result.
                    norm_peak_sample <= act_gelu_write ? act_gelu_data : activation_in;""")
    rtl = replace(rtl, "stage <= DOWN;\n                        max_activation <= 0;", "stage <= DOWN;")
    rtl = rtl.replace("norm_peak_sample", "written_sample").replace("norm_scan", "fused_scan").replace("use_norm_sample", "use_written_sample")
    dst.mkdir()
    for folder in ("rtl", "inference_rom"):
        shutil.copytree(src / folder, dst / folder)
    for ext in ("qpf", "qsf", "sdc"):
        shutil.copy2(src / f"tinygpt_de1.{ext}", dst)
    (dst / core).write_text(rtl, encoding="ascii")


if __name__ == "__main__":
    build()
