"""Track the LayerNorm peak as outputs are written, then reuse the usual quantizer."""
import shutil

from build_crossrow_div_overlap import section
from build_kv_schedule import ROOT, replace


def main():
    source = ROOT / "combined32_crossrow_div_overlap_ram_qk2"
    out = ROOT / "combined32_crossrow_div_overlap_ram_qk2_norm_peak"
    core = "rtl/tinygpt_core.sv"
    text = (source / core).read_text()
    text = replace(text, """    wire [31:0] abs_activation = activation_in < 0 ? $unsigned(-activation_in) : $unsigned(activation_in);
    wire [31:0] next_max = abs_activation > max_activation ? abs_activation : max_activation;""", """    logic signed [31:0] norm_peak_sample;
    // These projections receive freshly normalized activations. PROJECT and DOWN
    // still discover their peak via the original RAM scan.
    wire norm_scan = stage == QKV || stage == UP || stage == LOGITS;
    wire use_norm_sample = state == N_WAIT || (state == Q_SCAN && norm_scan);
    wire signed [31:0] peak_sample = use_norm_sample ? norm_peak_sample : activation_in;
    wire [31:0] abs_activation = peak_sample < 0 ? $unsigned(-peak_sample) : $unsigned(peak_sample);
    wire [31:0] next_max = abs_activation > max_activation ? abs_activation : max_activation;""")
    text = replace(text, """                N_INDEX: begin
                    inv_address <= {exponent, fraction_bits[6:0]};
                    state <= N_WAIT;
                end
                N_WAIT: state <= N_MUL;""", """                N_INDEX: begin
                    inv_address <= {exponent, fraction_bits[6:0]};
                    max_activation <= 0;
                    state <= N_WAIT;
                end
                N_WAIT: begin
                    // The previous normalized value is already registered.
                    if (index != 0)
                        max_activation <= next_max;
                    state <= N_MUL;
                end""")
    old = section(text, "                N_WRITE: begin", "                Q_PACK: begin")
    new = replace(old, "                N_WRITE: begin\n",
                  "                N_WRITE: begin\n                    norm_peak_sample <= norm_value;\n")
    new = replace(new, "                        max_activation <= 0;\n", "")
    new = replace(new, "                    if (index == input_count - 1'b1) begin",
                  "                    if (norm_scan || index == input_count - 1'b1) begin")
    text = replace(text, old, new)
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
