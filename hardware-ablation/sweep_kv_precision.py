"""Sweep K/V precision on the same teacher-forced contexts for every format."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import torch

SOURCE = Path(__file__).resolve().parents[1] / "TinyGPT-FPGA-upload"
sys.path.insert(0, str(SOURCE))
from integer_model import IntegerModel, quantize_kv, signed24

FORMATS = ((24, 24), (8, 8), (8, 4), (4, 8), (4, 4))


def bytes_per_position(key, value):
    return sum(32 * bits + (10 if bits < 24 else 0) for bits in (key, value)) / 8


def measure(model, rows):
    counts = {pair: {"correct": 0, "agreement": 0, "loss": 0.0} for pair in FORMATS}
    for row in rows:
        vectors, (q, k, v) = model.project_context(list(row[:-1]))
        q = signed24(q)
        keys = {bits: quantize_kv(k, bits) for bits in (24, 8, 4)}
        values = {bits: quantize_kv(v, bits) for bits in (24, 8, 4)}
        for end in range(40, 56):
            for key, value in FORMATS:
                logits = model.logits_from_kv(vectors[end-1], q[end-1], keys[key][:end], values[value][:end])
                top = int(logits.argmax())
                if (key, value) == (24, 24):
                    baseline_top = top
                entry = counts[key, value]
                entry["correct"] += top == row[end]
                entry["agreement"] += top == baseline_top
                entry["loss"] -= float((logits.double() / 1024).log_softmax(dim=0)[row[end]])
    targets = len(rows) * 16
    return {
        f"K{key}/V{value}": {
            "targets": targets,
            "correct": entry["correct"],
            "top1": entry["correct"] / targets,
            "agreement": entry["agreement"] / targets,
            "perplexity": math.exp(entry["loss"] / targets),
            "logical_bytes_per_position": bytes_per_position(key, value),
        }
        for (key, value), entry in counts.items()
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    torch.set_num_threads(1)
    text = (SOURCE / "valid.txt").read_bytes()
    rows = [line[:56] for line in text.splitlines() if len(line) >= 56 and line.isascii()][:80]
    if len(rows) != 80:
        raise ValueError("Expected 80 ASCII validation excerpts")
    manifest = json.loads((SOURCE / "inference_rom" / "checkpoint.json").read_text())
    result = {"validation_sha256": hashlib.sha256(text).hexdigest(),
              "target_offsets": [40, 55], "profiles": {}}
    for profile, checkpoint in manifest.items():
        path = SOURCE / checkpoint["checkpoint"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != checkpoint["sha256"]:
            raise ValueError(f"{profile} checkpoint hash mismatch")
        model = IntegerModel(path)
        result["profiles"][profile] = {
            "original_16_excerpts": measure(model, rows[:16]),
            "additional_64_excerpts": measure(model, rows[16:]),
        }
        print(f"{profile}: evaluated five formats on 1,280 targets", flush=True)
    with args.out.open("x", encoding="ascii") as file:
        json.dump(result, file, indent=2)
        file.write("\n")


if __name__ == "__main__":
    main()
