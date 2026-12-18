"""Check KV RTL logits and compare next-byte quality on a fixed validation sample."""
import argparse
import hashlib
import json
import re
from pathlib import Path

import torch

from integer_model import IntegerModel

ROOT = Path(__file__).resolve().parent
DEFAULT_BUILD = ROOT.parent / "cycle-profile" / "kv-build"
PROMPTS = {7: "the", 0: "Once", 6: "A" * 16}
MODES = (32, 24, 4)


def parse_sim(build, bits):
    traces = {}
    cycles = {}
    for line in (build / str(bits) / "modelsim.log").read_text().splitlines():
        if line.startswith("# LOGITS,"):
            _, profile, prompt, index, packed = line.split(",")
            raw = bytes.fromhex(packed)
            traces[int(profile), int(prompt), int(index)] = [
                int.from_bytes(raw[i:i + 4], "big", signed=True)
                for i in range(len(raw) - 4, -1, -4)
            ]
        if line.startswith("# PROFILE,"):
            _, prompt, profile, _, total, first, decode, *_ = line.split(",")
            cycles[int(profile), prompt] = {
                "total": int(total), "first": int(first), "decode": int(decode),
                "cycles_per_token_after_first": int(decode) / 23,
            }
    expected_traces = {(p, prompt, i) for p in range(2) for prompt in PROMPTS for i in range(24)}
    if set(traces) != expected_traces or len(cycles) != 6:
        raise ValueError(f"Incomplete ModelSim output for KV_BITS={bits}")
    return traces, cycles


def check_reference(model, profile, bits, traces):
    for prompt_index, prompt in PROMPTS.items():
        ids = list(prompt.encode("ascii"))
        for i in range(24):
            logits = model.logits(ids, bits)
            actual = torch.tensor(traces[profile, prompt_index, i])
            if not torch.equal(logits, actual):
                raise ValueError(
                    f"RTL/Python mismatch: cache={bits}, profile={profile}, prompt={prompt!r}, "
                    f"step={i}, differing logits={(logits != actual).sum().item()}, "
                    f"max absolute difference={(logits - actual).abs().max().item()}"
                )
            ids.append(int(logits.argmax()))


def validation_sample():
    rows = []
    for line in (ROOT / "valid.txt").read_bytes().splitlines():
        if len(line) >= 56 and line.isascii():
            rows.append(line[:56])
        if len(rows) == 16:
            break
    return [(list(row[:i]), row[i]) for row in rows for i in range(40, 56)]


def measure_quality(model, sample):
    hits = {24: 0, 4: 0}
    nll = {24: 0.0, 4: 0.0}
    agree = 0
    for ids, target in sample:
        baseline = model.logits(ids, 24)
        compressed = model.logits(ids, 4)
        agree += int(baseline.argmax() == compressed.argmax())
        for bits, scores in ((24, baseline), (4, compressed)):
            hits[bits] += int(scores.argmax() == target)
            nll[bits] -= float((scores.double() / 1024).log_softmax(dim=0)[target])
    return {
        "targets": len(sample),
        "top1_agreement": agree,
        "correct": hits,
        "perplexity": {bits: float(torch.exp(torch.tensor(loss / len(sample)))) for bits, loss in nll.items()},
    }


def mapped_memory(build, bits):
    directory = build / str(bits)
    reports = (
        directory / "core_output" / "tinygpt_core.map.rpt",
        directory / "inference_output" / "tinygpt_de1.map.rpt",
    )
    for report in reports:
        if not report.exists():
            continue
        text = report.read_text(errors="replace")
        entity = re.search(r"Source assignments for [^\n]*?kv_cache[^\n]*?\|altsyncram_(\w+):", text)
        if entity is None:
            continue
        netlist = directory / "db" / f"altsyncram_{entity.group(1)}.tdf"
        text = netlist.read_text(errors="replace")
        match = re.search(r"^--synthesis_resources\s*=\s*M10K\s+(\d+)", text, re.MULTILINE)
        if match is None:
            raise ValueError(f"No M10K resource annotation in {netlist}")
        return {"kv_m10k": int(match.group(1)), "netlist": str(netlist.relative_to(build))}
    return None


def fitted_memory(build, bits):
    reports = build / str(bits) / "core_output"
    summary = reports / "tinygpt_core.fit.summary"
    report = reports / "tinygpt_core.fit.rpt"
    if not summary.exists() or not report.exists():
        return None
    fields = dict(line.split(" : ", 1) for line in summary.read_text().splitlines() if " : " in line)
    if not fields.get("Fitter Status", "").startswith("Successful"):
        return None
    for line in report.read_text(errors="replace").splitlines():
        cells = [cell.strip() for cell in line.strip().strip(";").split(";")]
        if len(cells) >= 19 and "kv_cache" in cells[0] and cells[2] == "Simple Dual Port":
            return {
                "kv_m10k": int(cells[18]),
                "kv_implemented_bits": int(cells[17]),
                "core_m10k": int(fields["Total RAM Blocks"].split()[0]),
                "core_alms": int(fields["Logic utilization (in ALMs)"].split()[0].replace(",", "")),
            }
    raise ValueError(f"Could not locate the KV cache in the fit report for KV_BITS={bits}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", type=Path, default=DEFAULT_BUILD)
    args = parser.parse_args()
    torch.set_num_threads(1)
    sim = {bits: parse_sim(args.build, bits) for bits in MODES}
    if sim[32] != sim[24]:
        raise ValueError("32-bit and 24-bit ModelSim traces or cycle counts differ")
    paths = json.loads((ROOT / "inference_rom" / "checkpoint.json").read_text())
    result = {}
    sample = validation_sample()
    for profile, name in enumerate(("general", "creative")):
        path = ROOT / paths[name]["checkpoint"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != paths[name]["sha256"]:
            raise ValueError(f"{name} checkpoint hash differs from the RTL ROM manifest")
        model = IntegerModel(path)
        for bits in (24, 4):
            check_reference(model, profile, bits, sim[bits][0])
        result[name] = {
            "quality": measure_quality(model, sample),
            "cycles": {bits: {prompt: sim[bits][1][profile, prompt] for prompt in PROMPTS.values()}
                       for bits in MODES},
        }
        print(f"{name}: verified all 72 logits vectors for each tested cache format", flush=True)
    result["synthesis"] = {bits: mapped_memory(args.build, bits) for bits in MODES}
    result["fit"] = {bits: fitted_memory(args.build, bits) for bits in MODES}
    payload = json.dumps(result, indent=2) + "\n"
    (args.build / "results.json").write_text(payload, encoding="ascii")
    print(payload)


if __name__ == "__main__":
    main()
