import hashlib
import json
from pathlib import Path

import torch
from torch.nn import functional as F

from train import CONFIGS, TinyGPT, generate

ROOT = Path(__file__).resolve().parent
CHECKPOINT = ROOT / "runs/extended/baseline.pt"
OUTPUT = ROOT / "fpga_weights"
LANES = 16


def quantize_rows(values):
    scales = values.abs().amax(dim=1, keepdim=True).clamp_min(1e-12) / 127
    return (values / scales).round().clamp(-127, 127).to(torch.int8), scales


def write_hex(name, rows, bits):
    mask = (1 << bits) - 1
    content = "".join(f"{value & mask:0{bits // 4}x}\n" for value in rows)
    (OUTPUT / name).write_text(content, encoding="ascii", newline="\n")


def pack_tiles(values):
    for row in values.tolist():
        for base in range(0, len(row), LANES):
            yield sum((value & 0xff) << (8 * lane)
                      for lane, value in enumerate(row[base:base + LANES]))


@torch.inference_mode()
def main():
    torch.set_num_threads(1)
    checkpoint = torch.load(CHECKPOINT, map_location="cpu", weights_only=True)
    if tuple(checkpoint["config"]) != CONFIGS["baseline"]:
        raise ValueError("Expected the single-layer baseline checkpoint")
    model = TinyGPT(*checkpoint["config"]).eval()
    model.load_state_dict(checkpoint["state_dict"])
    block = model.blocks[0]
    matrices = {
        "tokens": model.tokens.weight,
        "positions": model.positions.weight,
        "qkv": block.qkv.weight,
        "projection": block.projection.weight,
        "ffn_up": block.ffn[0].weight,
        "ffn_down": block.ffn[2].weight,
    }
    OUTPUT.mkdir(exist_ok=True)
    manifest = {
        "checkpoint_sha256": hashlib.sha256(CHECKPOINT.read_bytes()).hexdigest(),
        "config": checkpoint["config"],
        "context": model.positions.num_embeddings,
        "vocab": model.tokens.num_embeddings,
        "lm_head": "tokens",
        "lanes": LANES,
        "weights": {},
    }
    for name, values in matrices.items():
        quantized, scales = quantize_rows(values)
        filename = f"{name}.hex"
        write_hex(filename, pack_tiles(quantized), LANES * 8)
        manifest["weights"][name] = {
            "file": filename, "shape": list(values.shape),
            "scales": scales.flatten().tolist(),
        }
    manifest["float_parameters"] = {
        name: values.tolist() for name, values in model.state_dict().items()
        if name.endswith(".bias") or "norm" in name
    }

    ids = torch.tensor(list(b"Once"))
    activation = block.norm1(model.tokens(ids) + model.positions(torch.arange(len(ids))))[-1:]
    x, x_scale = quantize_rows(activation)
    w, w_scale = quantize_rows(block.qkv.weight)
    sums = w.to(torch.int32) @ x.flatten().to(torch.int32)
    effective = sums.float() * x_scale.item() * w_scale.flatten()
    torch.testing.assert_close(effective, F.linear(x.float() * x_scale, w.float() * w_scale).flatten())
    write_hex("qkv_once_input.hex", pack_tiles(x), LANES * 8)
    write_hex("qkv_once_sums.hex", sums.tolist(), 32)
    manifest["qkv_fixture"] = {"prompt": "Once", "position": 3, "activation_scale": x_scale.item()}
    for values in matrices.values():
        q, scale = quantize_rows(values)
        values.copy_(q * scale)
    manifest["weight_only_greedy_once"] = generate(model, "Once", 16, False)
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Exported {sum(values.numel() for values in matrices.values()):,} INT8 weights.")
    print(repr("Once" + manifest["weight_only_greedy_once"]))


if __name__ == "__main__":
    main()
