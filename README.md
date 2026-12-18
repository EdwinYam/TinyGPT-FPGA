# TinyGPT and Qwen on DE1-SoC

Two SystemVerilog language-model implementations for the Cyclone V 5CSEMA5F31C6. Start with [TinyGPT](tinygpt/README.md) for the character model or [DDR128](d3/DDR128.md) for the Qwen2.5-0.5B-Instruct decoder.

| Directory | Contents |
|---|---|
| [tinygpt](tinygpt/SPEC_zh.md) | Training, fixed-point reference, ROMs, RTL, testbenches and board UI |
| [hardware-ablation](hardware-ablation/evaluation/README.md) | TinyGPT evaluation vectors and architecture studies. Generated experiment builds are excluded. |
| [reconstruction](reconstruction/) | TinyGPT teaching exercises and JavaScript checks |
| [qwen_fpga](qwen_fpga/README.md) | Early dot product and [DDR3 measurements](qwen_fpga/ddr_probe/RESULTS.md) |
| [d3](d3/) | Qwen decoder milestones, [MLP calibration](d3/RESCUE.md), DDR-backed KV cache and board captures |

## Recheck the archived board results

Run `python d3/check_archive.py` from the repository root with Python 3.10+. No model download, FPGA or third-party packages are needed. The check compares saved captures against the fixed-point reference. It does not rerun inference.

At 110 MHz, three repetitions with seed ID 9707 produced 384 matching predictions in 38.262 seconds (10.036 tokens/s including JTAG control, 10.066 core). This excludes model upload. Position 127 reached 9.91 tokens/s. The [sample](d3/kv128/generated.txt) contains repetition. See [resource use](d3/ddr128.fit.summary) and [timing](d3/ddr128.sta.summary).

A separate 93-position short-text diagnostic measured perplexity of 531.96 for fast8, 48.99 after outgptq calibration and 36.75 for BF16 weights with FP32 arithmetic. These are offline measurements on reused examples. Long-context quality remains unmeasured.

## Development

Run scripts inside their project directories. TinyGPT uses the [board guide](tinygpt/SPEC_zh.md). For Qwen, read [offline setup](d3/SETUP.md) before using the board. The latest Quartus project is d3/ddr128.qpf. The older QPF files are experiments.

The original project tree remains available in [530c2d8](https://github.com/EdwinYam/TinyGPT-FPGA/tree/530c2d8). Build caches, workstation-specific tools and Qwen model images are excluded from the new tree.
## TinyGPT hardware experiments

[Board-verified QK4 RTL](hardware-ablation/build/s261215165500915980_0_qk4/rtl/tinygpt_core.sv) and [search results](hardware-ablation/AUTONOMOUS_SEARCH.md) are separate from the classroom baseline. See also the [weight reuse microbenchmark](hardware-ablation/gemm-benchmark/README.md). Historical lab notes may refer to local logs, intermediate runs and bitstreams omitted here.

Run `node reconstruction/verify.mjs all solution` to test the teaching model.
