import argparse
import hashlib
import json
import math
from pathlib import Path

import torch
from torch.nn import functional as F

from export_fpga import CHECKPOINT
from finetune import ROOT, corpus, prefixes
from integer_model import EXTRA_PROMPTS, OUTPUT_CHARS, IntegerModel
from train import PROMPTS

EVAL_PROMPTS = (
    *PROMPTS, *EXTRA_PROMPTS, "At night", "The wizard", "I can",
    "A purple cat", "The alien", "A frog in", "The giant",
    "The dragon sneezed", "The moon ate", "A fox stole",
)


def evaluate_fixed(model, validation, starts):
    rng = torch.Generator().manual_seed(18535)
    x, y = prefixes(validation, starts, 128, rng)
    logits = []
    labels = []
    for prefix, next_token in zip(x.tolist(), y.tolist()):
        for length in (2, 3, 4, 6, 8, 12, 16):
            logits.append(model.logits(prefix[:length]))
            labels.append(next_token[length - 1])
    logits = torch.stack(logits).double() / 1024
    labels = torch.tensor(labels)
    return {
        "accuracy": (logits.argmax(-1) == labels).double().mean().item(),
        "char_perplexity": math.exp(F.cross_entropy(logits, labels).item()),
        "evaluated_characters": len(labels),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoints", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "runs/storyteller/fixed_comparison.json")
    args = parser.parse_args()
    torch.set_num_threads(1)
    validation, starts = corpus(ROOT / "valid.txt")
    report = []
    for path in (CHECKPOINT, *args.checkpoints):
        model = IntegerModel(path)
        result = {
            "checkpoint": str(path),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "short_prefix": evaluate_fixed(model, validation, starts),
            "samples": {prompt: model.generate(prompt, OUTPUT_CHARS) for prompt in EVAL_PROMPTS},
        }
        report.append(result)
        print(path, json.dumps(result["short_prefix"]), flush=True)
        for prompt, continuation in result["samples"].items():
            print(repr(prompt + continuation), flush=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()


