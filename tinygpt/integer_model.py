import argparse
import hashlib
import json
import math
from pathlib import Path

import torch

from export_fpga import CHECKPOINT, quantize_rows
from train import TinyGPT, PROMPTS

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "inference_rom"
Q = 1024
WIDTH = 32


def hex_file(directory, name, values, bits):
    mask = (1 << bits) - 1
    (directory / f"{name}.hex").write_text(
        "".join(f"{int(value) & mask:0{bits // 4}x}\n" for value in values),
        encoding="ascii", newline="\n",
    )


def rounded_shift(x, shift):
    return (x + ((1 << shift) >> 1)) >> shift


def quantized(x):
    return (x * Q).round().to(torch.int64)


def signed24(values):
    return ((values + (1 << 23)) & ((1 << 24) - 1)) - (1 << 23)


def quantize_kv(values, bits):
    """Round-trip 16-feature blocks through a shared power-of-two scale."""
    if bits in (24, 32):
        return signed24(values)
    if bits not in (4, 8):
        raise ValueError(f"Unsupported KV precision: {bits}")
    blocks = signed24(values).reshape(-1, 16)
    peak = blocks.abs().amax(dim=1, keepdim=True)
    limit = (1 << (bits - 1)) - 1
    shift = torch.zeros_like(peak)
    for bit in range(25 - bits):
        shift += peak > (limit << bit)
    codes = rounded_shift(blocks, shift).clamp(-limit, limit)
    return (codes << shift).clamp(-(1 << 23), (1 << 23) - 1).reshape_as(values)


def int4_kv(values):
    """Round-trip through the original INT4 RTL format."""
    return quantize_kv(values, 4)


class IntegerModel:
    def __init__(self, path=CHECKPOINT):
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
        model = TinyGPT(*checkpoint["config"]).eval()
        model.load_state_dict(checkpoint["state_dict"])
        block = model.blocks[0]
        self.embed = [quantized(e.weight) for e in (model.tokens, model.positions)]
        self.matrices = []
        for layer in (block.qkv, block.projection, block.ffn[0], block.ffn[2], model.tokens):
            weight, scale = quantize_rows(layer.weight)
            bias = getattr(layer, "bias", None)
            self.matrices.append((weight.long(), (scale.flatten() * (1 << 20)).round().long(),
                                  quantized(bias) if bias is not None else torch.zeros(128, dtype=torch.long)))
        self.norms = [(quantized(layer.weight), quantized(layer.bias))
                      for layer in (block.norm1, block.norm2, model.norm)]
        self.inv = [
            min((1 << 23) - 1, round((1 << 26) / math.sqrt(max(1, (128 + b) * 2.0 ** (e - 7)))))
            for e in range(32) for b in range(128)
        ]
        self.exp = [round(16384 * math.exp(-i / 16)) for i in range(256)]
        self.gelu = quantized(torch.nn.functional.gelu(
            torch.arange(-256, 257, dtype=torch.float64) / 32, approximate="tanh"
        )).tolist()

    def linear(self, stage, x):
        w, scale, bias = self.matrices[stage]
        maximum = int(x.abs().max())
        shift = max(0, maximum.bit_length() - 7)
        activation = rounded_shift(x, shift).clamp(-127, 127)
        return rounded_shift((w @ activation) * scale, 20 - shift) + bias

    def norm(self, stage, x):
        center = x - (int(x.sum()) >> 5)
        variance = (int((center * center).sum()) >> 5) + 10
        e = variance.bit_length() - 1
        fraction = ((variance << 7) >> e) & 127
        gamma, beta = self.norms[stage]
        return rounded_shift(rounded_shift(center * self.inv[128 * e + fraction], 16) * gamma, 10) + beta

    def project_context(self, ids):
        vectors = self.embed[0][ids] + self.embed[1][:len(ids)]
        qkv = torch.stack([self.linear(0, self.norm(0, row)) for row in vectors])
        return vectors, qkv.split(WIDTH, dim=1)

    def logits(self, ids, kv_bits=32):
        vectors, (q, k, v) = self.project_context(ids)
        key_bits, value_bits = (kv_bits, kv_bits) if isinstance(kv_bits, int) else kv_bits
        return self.logits_from_kv(vectors[-1], signed24(q[-1]),
                                   quantize_kv(k, key_bits), quantize_kv(v, value_bits))

    def logits_from_kv(self, vector, query, k, v):
        attention = []
        for i in (0, 16):
            score = (k[:, i:i+16] @ query[i:i+16]) >> 12
            table_idx = ((score.max() - score + 32) >> 6).clamp_max(255)
            weight = torch.tensor([self.exp[int(index)] for index in table_idx])
            total = weight @ v[:, i:i+16]
            attention.append(total.div(weight.sum(), rounding_mode="trunc"))
        hidden = vector + self.linear(1, torch.cat(attention))
        up = self.linear(2, self.norm(1, hidden))
        gelu = torch.tensor([int(u) if u > 8192 else 0 if u < -8192 else
                             self.gelu[256 + int((u + 16) >> 5)] for u in up])
        hidden += self.linear(3, gelu)
        return self.linear(4, self.norm(2, hidden))

    def token(self, ids):
        return int(self.logits(ids).argmax())

    def generate(self, prompt, count):
        ids = list(prompt.encode("ascii"))
        if not 1 <= len(ids) or len(ids) + count > 64:
            raise ValueError("Prompt and generated text must fit in the 64-character buffer")
        for _ in range(count):
            ids.append(self.token(ids))
        return bytes(ids[len(prompt):]).decode("ascii")

    def parameter_words(self):
        weights = []
        coefficients = []
        for w, s, b in self.matrices:
            for row in w.tolist():
                for tile in range(0, len(row), 16):
                    weights.append(sum((value & 255) << (8 * lane)
                                       for lane, value in enumerate(row[tile:tile+16])))
            coefficients.extend(((int(bias) & 0xFFFFFFFF) << 32) | int(scale)
                                for scale, bias in zip(s, b))
        norms = [(int(g) & 0xffff) | ((int(b) & 0xffff) << 16)
                 for gamma, beta in self.norms for g, b in zip(gamma, beta)]
        return weights, coefficients, torch.cat(self.embed).flatten().tolist(), norms


def export_roms(directory, models):
    directory.mkdir(parents=True, exist_ok=True)
    banks = [model.parameter_words() for model in models]
    for index, (name, depth, bits) in enumerate((
        ("weights", 1024, 128), ("coefficients", 512, 64), ("embedding", 8192, 16), ("norm", 128, 32)
    )):
        packed = []
        for bank in banks:
            words = bank[index]
            if len(words) > depth:
                raise ValueError(f"{name} bank is too large")
            packed.extend(words)
            packed.extend([0] * (depth - len(words)))
        hex_file(directory, name, packed, bits)
    model = models[0]
    for name, values, bits in (("inv", model.inv, 24), ("exp", model.exp, 16), ("gelu", model.gelu, 16)):
        hex_file(directory, name, values, bits)

# The FPGA accepts at most 16 prompt characters and generates 24.
MAX_PROMPT = 16
OUTPUT_CHARS = 24
EXTRA_PROMPTS = ("the", "I w", "He i", "The dragon", "A little robot", "The moon",
                 "A fox", "A robot baked", "At night, bats")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    parser.add_argument("--creative-checkpoint", type=Path)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    torch.set_num_threads(1)
    paths = [args.checkpoint, args.creative_checkpoint or args.checkpoint]
    models = [IntegerModel(path) for path in paths]
    export_roms(args.out, models)
    prompts = [*PROMPTS, "A" * MAX_PROMPT, *EXTRA_PROMPTS]
    assert all(len(prompt) <= MAX_PROMPT for prompt in prompts)
    samples = [{prompt: model.generate(prompt, OUTPUT_CHARS) for prompt in prompts}
               for model in models]
    names = ("general", "creative")
    (args.out / "reference.json").write_text(
        json.dumps(dict(zip(names, samples)), indent=2) + "\n", encoding="ascii")
    for name, profile_samples in zip(names, samples):
        hex_file(args.out, f"expected_{name}",
                 (int.from_bytes(text.encode("ascii"), "big") for text in profile_samples.values()), 8 * OUTPUT_CHARS)
    (args.out / "board_vectors.txt").write_text(
        "".join(f"{prompt.encode('ascii').hex()} {text.encode('ascii').hex()} {profile}\n"
                for profile, profile_samples in enumerate(samples)
                for prompt, text in profile_samples.items()),
        encoding="ascii",
    )
    (args.out / "checkpoint.json").write_text(json.dumps({
        name: {"checkpoint": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for name, path in zip(names, paths)
    }, indent=2) + "\n", encoding="ascii")
    for name, profile_samples in zip(names, samples):
        for prompt, continuation in profile_samples.items():
            print(name, repr(prompt + continuation))


if __name__ == "__main__":
    main()
