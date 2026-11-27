import argparse
import json
import math
import re
import unicodedata
from pathlib import Path

import torch
from torch.nn import functional as F

from train import CONFIGS, CONTEXT, TinyGPT, batch, evaluate, simulate_weight_quantization

ROOT = Path(__file__).resolve().parent
TRANSLATION = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"',
                            "—": "-", "–": "-", "…": "..."})


def corpus(path):
    text = path.read_bytes().decode("utf-8", errors="ignore")
    stories = text.split("<|endoftext|>")[:-1]
    text = "\n\n".join(story.strip() for story in stories if story.strip())
    data = unicodedata.normalize("NFKD", text.translate(TRANSLATION)).encode("ascii", errors="ignore")
    # Start windows at both story and sentence boundaries. Retain a separate
    # stream of uniform windows so training still sees arbitrary prompt slices.
    starts = [0] + [m.end() for m in re.finditer(rb'(?:[.!?]["\']?\s+|\n\n)(?=[A-Z"])', data)]
    starts = [start for start in starts if start < len(data) - CONTEXT]
    return torch.frombuffer(bytearray(data), dtype=torch.uint8), torch.tensor(starts)


def prefixes(data, starts, size, rng):
    offsets = starts[torch.randint(len(starts), (size, 1), generator=rng)]
    windows = data[offsets + torch.arange(CONTEXT + 1)].long()
    return windows[:, :-1], windows[:, 1:]


@torch.inference_mode()
def evaluate_prefixes(model, data, starts):
    rng = torch.Generator().manual_seed(8535)
    scored = (1, 2, 3, 5, 7, 11, 15)  # Prompt lengths 2–16.
    total_loss, correct, count = 0.0, 0, 0
    for _ in range(32):
        x, y = prefixes(data, starts, 16, rng)
        predicted = model(x)[:, scored, :]
        expected = y[:, scored]
        total_loss += F.cross_entropy(predicted.flatten(0, 1), expected.flatten(), reduction="sum").item()
        correct += (predicted.argmax(-1) == expected).sum().item()
        count += expected.numel()
    return {"char_perplexity": math.exp(total_loss / count), "accuracy": correct / count,
            "evaluated_characters": count}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--initial", type=Path, default=ROOT / "runs/extended/baseline.pt")
    parser.add_argument("--output", type=Path, default=ROOT / "runs/storyteller")
    parser.add_argument("--train", type=Path, default=ROOT / "train_extended.txt")
    parser.add_argument("--creative", type=Path)
    parser.add_argument("--creative-weight", type=float, default=0.45)
    parser.add_argument("--creative-batch", type=int, default=2)
    parser.add_argument("--steps", type=int, default=32000)
    parser.add_argument("--interval", type=int, default=4000)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if min(args.steps, args.interval, args.threads) < 1:
        parser.error("steps, interval, and threads must be positive")
    if not 1 <= args.creative_batch <= 8 or not (0 < args.creative_weight < math.inf):
        parser.error("creative batch must be between 1 and 8 and creative weight must be positive")
    torch.set_num_threads(args.threads)
    torch.manual_seed(7535)
    rng = torch.Generator().manual_seed(7535)
    training, train_starts = corpus(args.train)
    valid, valid_starts = corpus(ROOT / "valid.txt")
    if args.creative:
        stories = args.creative.read_bytes().splitlines()
        creative = b"\n\n".join(story.strip() for story in stories if story.strip())
        creative = creative + b" " * (CONTEXT + 1)
        boundaries = [0] + [match.end() for match in re.finditer(rb"\n\n", creative)]
        creative_data = torch.frombuffer(bytearray(creative), dtype=torch.uint8)
        creative_starts = torch.tensor(boundaries)
    saved = torch.load(args.initial, map_location="cpu", weights_only=True)
    if tuple(saved["config"]) != CONFIGS["baseline"]:
        raise ValueError("The trainer expects the FPGA baseline configuration")
    model = TinyGPT(*saved["config"])
    model.load_state_dict(saved["state_dict"])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0014)
    args.output.mkdir(parents=True, exist_ok=True)
    history = []

    def record(step):
        if step:
            torch.save({"config": saved["config"], "state_dict": model.state_dict()},
                       args.output / f"step_{step:05d}.pt")
        quantized = simulate_weight_quantization(model.eval())
        report = {"step": step, "validation": evaluate(quantized, valid),
                  "short_prefix": evaluate_prefixes(quantized, valid, valid_starts)}
        history.append(report)
        (args.output / "metrics.json").write_text(json.dumps(history, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report), flush=True)
        model.train()

    record(0)
    for step in range(1, args.steps + 1):
        rate = 0.00025 + 0.00115 * (1 + math.cos(math.pi * step / args.steps)) / 2
        optimizer.param_groups[0]["lr"] = rate
        random_x, random_y = batch(training, 12 - args.creative_batch if args.creative else 12, rng)
        prefix_x, prefix_y = prefixes(training, train_starts, 4, rng)
        x, targets = [random_x, prefix_x], [random_y, prefix_y]
        if args.creative:
            creative_x, creative_y = prefixes(creative_data, creative_starts, args.creative_batch, rng)
            x.append(creative_x)
            targets.append(creative_y)
        logits = model(torch.cat(x))
        targets = torch.cat(targets)
        losses = F.cross_entropy(logits.transpose(1, 2), targets, reduction="none")
        if args.creative:
            boundary = 16 - args.creative_batch
            loss = (losses[:boundary].mean() + 0.22 * losses[boundary-4:boundary, :16].mean()
                    + args.creative_weight * losses[boundary:, :32].mean())
        else:
            loss = losses.mean() + 0.28 * losses[-4:, :16].mean()
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if step % args.interval == 0 or step == args.steps:
            record(step)
        elif step % 1000 == 0:
            print(f"step {step}: loss {loss.item():.3f}", flush=True)


if __name__ == "__main__":
    main()




