import argparse
from pathlib import Path

import torch

from train import CONTEXT, TinyGPT, generate, simulate_weight_quantization


def main():
    parser = argparse.ArgumentParser(description="Generate an ASCII continuation from a TinyGPT checkpoint.")
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("prompt")
    parser.add_argument("--length", type=int, default=16)
    parser.add_argument("--sample", action="store_true", help="Use seeded top-8 sampling.")
    parser.add_argument("--int8-weights", action="store_true",
                        help="Simulate INT8 weight quantization with FP32 operators.")
    args = parser.parse_args()
    if not args.prompt.isascii() or not 1 <= len(args.prompt) <= CONTEXT:
        parser.error(f"prompt must contain 1 to {CONTEXT} ASCII characters")
    if args.length < 1:
        parser.error("length must be positive")

    torch.set_num_threads(1)
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    model = TinyGPT(*checkpoint["config"]).eval()
    model.load_state_dict(checkpoint["state_dict"])
    if args.int8_weights:
        model = simulate_weight_quantization(model)
    continuation = generate(model, args.prompt, args.length, args.sample)
    print(args.prompt + continuation)


if __name__ == "__main__":
    main()
