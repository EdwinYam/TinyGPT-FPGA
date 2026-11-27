import argparse
import copy
import json
import math
import time
import unicodedata
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F

CONTEXT = 64
VOCAB = 128
CONFIGS = {"baseline": (1, 32, 2), "target": (2, 64, 4)}
PROMPTS = ("Once", "One day", "The little dog", "Lily found a", "A dragon lost", "In the forest")


class Block(nn.Module):
    def __init__(self, width, heads):
        super().__init__()
        self.heads = heads
        self.norm1 = nn.LayerNorm(width)
        self.qkv = nn.Linear(width, 3 * width)
        self.projection = nn.Linear(width, width)
        self.norm2 = nn.LayerNorm(width)
        self.ffn = nn.Sequential(nn.Linear(width, 4 * width),
                                 nn.GELU(approximate="tanh"),
                                 nn.Linear(4 * width, width))

    def forward(self, x):
        batch, length, width = x.shape
        q, k, v = [
            part.reshape(batch, length, self.heads, width // self.heads).transpose(1, 2)
            for part in self.qkv(self.norm1(x)).chunk(3, dim=-1)
        ]
        attention = F.scaled_dot_product_attention(q, k, v, is_causal=True)
        x = x + self.projection(attention.transpose(1, 2).reshape(batch, length, width))
        return x + self.ffn(self.norm2(x))


class TinyGPT(nn.Module):
    def __init__(self, layers, width, heads):
        super().__init__()
        self.tokens = nn.Embedding(VOCAB, width)
        self.positions = nn.Embedding(CONTEXT, width)
        self.blocks = nn.Sequential(*(Block(width, heads) for _ in range(layers)))
        self.norm = nn.LayerNorm(width)
        for module in self.modules():
            if isinstance(module, (nn.Embedding, nn.Linear)):
                nn.init.normal_(module.weight, std=0.02)
            if isinstance(module, nn.Linear):
                nn.init.zeros_(module.bias)

    def forward(self, ids):
        x = self.tokens(ids) + self.positions(torch.arange(ids.size(1), device=ids.device))
        return F.linear(self.norm(self.blocks(x)), self.tokens.weight)


def read_corpus(path):
    # Keep complete stories when using a byte-range prefix of the dataset.
    raw = path.read_bytes().decode("utf-8", errors="ignore")
    stories = raw.split("<|endoftext|>")
    if len(stories) < 2:
        raise ValueError(f"No TinyStories delimiter in {path}")
    clean = "\n\n".join(story.strip() for story in stories[:-1] if story.strip())
    clean = clean.translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"',
                                          "—": "-", "–": "-", "…": "..."}))
    ascii_bytes = unicodedata.normalize("NFKD", clean).encode("ascii", errors="ignore")
    return torch.tensor(bytearray(ascii_bytes), dtype=torch.uint8)


def batch(data, size, rng):
    starts = torch.randint(len(data) - CONTEXT, (size, 1), generator=rng)
    windows = data[starts + torch.arange(CONTEXT + 1)].long()
    return windows[:, :-1], windows[:, 1:]


@torch.inference_mode()
def evaluate(model, data):
    rng = torch.Generator().manual_seed(535)
    loss, correct, count = 0.0, 0, 0
    for _ in range(32):
        x, y = batch(data, 16, rng)
        logits = model(x)
        loss += F.cross_entropy(logits.flatten(0, 1), y.flatten(), reduction="sum").item()
        correct += (logits.argmax(-1) == y).sum().item()
        count += y.numel()
    return {"char_perplexity": math.exp(loss / count), "accuracy": correct / count,
            "evaluated_characters": count}


@torch.inference_mode()
def generate(model, prompt, length, sample):
    ids = list(prompt.encode("ascii"))
    rng = torch.Generator().manual_seed(535)
    for _ in range(length):
        logits = model(torch.tensor([ids[-CONTEXT:]]))[0, -1]
        if sample:
            values, indices = logits.topk(8)
            picked = torch.multinomial((values / 0.8).softmax(0), 1, generator=rng)
            ids.append(indices[picked].item())
        else:
            ids.append(logits.argmax().item())
    return bytes(ids[len(prompt):]).decode("ascii")


@torch.no_grad()
def simulate_weight_quantization(model):
    quantized = copy.deepcopy(model)
    for module in quantized.modules():
        if isinstance(module, (nn.Embedding, nn.Linear)):
            scale = module.weight.abs().amax(dim=1, keepdim=True).clamp_min(1e-12) / 127
            int8 = (module.weight / scale).round().clamp(-127, 127).to(torch.int8)
            module.weight.copy_(int8 * scale)
    return quantized


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("config", choices=CONFIGS)
    parser.add_argument("--steps", type=int, default=1500)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--seed", type=int, default=535)
    parser.add_argument("--output", type=Path, default=Path("runs"))
    args = parser.parse_args()
    if min(args.steps, args.batch_size, args.threads) < 1:
        parser.error("steps, batch size and threads must be positive")
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    rng = torch.Generator().manual_seed(args.seed)
    root = Path(__file__).resolve().parent
    train, valid = (read_corpus(root / f"{split}.txt") for split in ("train", "valid"))
    model = TinyGPT(*CONFIGS[args.config])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.003)
    started = time.perf_counter()
    for step in range(1, args.steps + 1):
        x, y = batch(train, args.batch_size, rng)
        loss = F.cross_entropy(model(x).flatten(0, 1), y.flatten())
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if step == 1 or step % 250 == 0:
            print(f"{args.config} step {step}/{args.steps}, loss {loss.item():.3f}", flush=True)

    result = {
        "settings": {**vars(args), "output": str(args.output)},
        "torch": str(torch.__version__),
        "parameters": sum(p.numel() for p in model.parameters()),
        "train_corpus_chars": len(train),
        "validation_corpus_chars": len(valid),
        "training_seconds": round(time.perf_counter() - started, 1),
        "results": {},
    }
    model.eval()
    out = root / args.output
    out.mkdir(parents=True, exist_ok=True)
    torch.save({"config": CONFIGS[args.config], "state_dict": model.state_dict()},
               out / f"{args.config}.pt")
    for name, candidate in (("fp32", model), ("int8_weights_simulated", simulate_weight_quantization(model))):
        result["results"][name] = {
            **evaluate(candidate, valid),
            "samples": [{
                "prompt": prompt,
                "greedy_16": generate(candidate, prompt, 16, False),
                "greedy_80": generate(candidate, prompt, 80, False),
                "top8_80": generate(candidate, prompt, 80, True),
            } for prompt in PROMPTS],
        }
    (out / f"{args.config}.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()


