"""Attribute every evaluation-v1 token cycle to a core phase in ModelSim."""
import argparse
import csv
from pathlib import Path

from evaluate import digest, fixture, prepare_sim, project, simulate, snapshot, write_json

PHASES = {
    "embedding": ("EMB_TOKEN", "EMB_POS", "EMB_SAVE"),
    "layer_norm": ("N_SUM", "N_VAR", "N_INDEX", "N_WAIT", "N_MUL", "N_WRITE"),
    "activation_quant": ("Q_SCAN", "Q_PACK"),
    "gemv": ("G_FETCH", "G_SEND", "G_SCALE", "G_STORE"),
    "gelu": ("GELU_FETCH", "GELU_SAVE"),
    "qk": ("K_FETCH", "K_ADD"),
    "softmax_exp": ("E_FETCH", "E_SAVE"),
    "weighted_v": ("V_FETCH", "V_ADD"),
    "divider_control": ("DIV_START", "DIV_WAIT"),
    "emit": ("EMIT",),
}


def monitor():
    counts = ", ".join(f"phase_cycles[{i}]" for i in range(len(PHASES)))
    states = "\n".join(
        f"            {', '.join(chr(34) + state + chr(34) for state in names)}: phase = {i};"
        for i, names in enumerate(PHASES.values())
    )
    return f"""
    int phase_cycles [0:{len(PHASES) - 1}];
    int phase;
    always @(posedge clk) begin
        if (reset) begin
            foreach (phase_cycles[i]) phase_cycles[i] = 0;
        end else if (busy) begin
            case (dut.state.name())
{states}
                default: $fatal(1, "Unclassified busy state %s", dut.state.name());
            endcase
            phase_cycles[phase]++;
            if (dut.state.name() == "EMIT") begin
                $display("PHASE,{','.join(['%0d'] * len(PHASES))}", {counts});
                foreach (phase_cycles[i]) phase_cycles[i] = 0;
            end
        end
    end
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    build, logs = out / "snapshot", out / "logs"
    hashes = snapshot(project(args.project), build)
    tb = build / "tinygpt_eval_tb.sv"
    tb.write_text(tb.read_text().replace("endmodule", monitor() + "endmodule"), encoding="ascii")
    write_json(out / "manifest.json", {"project": args.project, "input_hashes": hashes,
                                      "classification": PHASES, "instrumented_testbench_sha256": digest(tb)})
    logs.mkdir()
    prepare_sim(build, logs)
    _, tokens = simulate(build, logs, "profile")
    lines = (logs / "profile.log").read_text().splitlines()
    phases = [list(map(int, line.split(",")[1:])) for line in lines if line.startswith("# PHASE,")]
    cases = fixture()
    with (out / "phases.csv").open("x", newline="", encoding="ascii") as file:
        writer = csv.writer(file)
        writer.writerow(["request_id", "prompt", "profile", "token", "context", "cycles", *PHASES])
        for ((request, token), info), counts in zip(sorted(tokens.items()), phases, strict=True):
            prompt, profile, _ = cases[request]
            if len(counts) != len(PHASES) or sum(counts) != info["cycles"]:
                raise ValueError(f"Cycle attribution differs at request {request}, token {token}")
            writer.writerow([request, prompt, profile, token, info["context"], info["cycles"], *counts])
    print(f"Verified {len(tokens)} token intervals in {out / 'phases.csv'}", flush=True)


if __name__ == "__main__":
    main()
