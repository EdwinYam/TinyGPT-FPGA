# TinyTorch-XPU on DE1-SoC

A programmable Q8.8 tensor processor with a C++ functional simulator, Python autograd and an FPGA command queue. This branch includes the earlier TinyGPT and Qwen designs for comparison. **The v0.3 measurements use a 4×3 input and a 3×2 linear layer with ReLU.** Qwen runs on the separate D3–D6 decoder.

[Hardware and ISA](xpu0/ISA.md) · [C++ runtime](xpu0/runtime/README.md) · [Queue API](tinytorch-xpu/QUEUE.md) · [Board results](tinytorch-xpu/RESULTS-v03.md) · [Raw measurements](tinytorch-xpu/data/v03/)

## Start here

| Area | Entry point |
|---|---|
| Qwen decoder experiments | [D4 profiler](d4/RESULTS.md), [D5 weight reuse](d5/RESULTS.md), [D6 scheduling](d6/RESULTS.md) |
| Programmable hardware | [XPU-0](xpu0/README.md), [example programs](xpu0/examples.cpp), [validation](xpu0/RESULTS.md) |
| Framework and training | [v0.1 autograd](tinytorch-xpu/README.md), [v0.2 persistent execution](tinytorch-xpu/PERSISTENT.md) |
| Asynchronous execution | [v0.3 RTL](tinytorch-xpu/queue/queue.sv), [Python queue](tinytorch-xpu/tinytorch/graph_queue.py), [benchmark](tinytorch-xpu/queue_bench.py) |

## Recheck XPU measurements offline

Run from the repository root with Python 3.10 or newer. No board, compiler, model download or third-party package is needed for these archive checks.

~~~sh
python xpu0/verify.py
python tinytorch-xpu/verify.py
python tinytorch-xpu/resident_verify.py
python tinytorch-xpu/queue_verify.py
~~~

## What the board measurements show

Median microseconds per graph with matched readback policies. Single calls fetch every result. Each 1,000-step replay fetches the final snapshot once.

| Workload | v0.2 JTAG | v0.3 JTAG | v0.2 / v0.3 |
|---|---:|---:|---:|
| Train, update and predict once | 9,341.40 | 11,512.20 | 0.81× |
| Inference once | 1,908.25 | 4,054.30 | 0.47× |
| Training replay ×1,000 | 1,424.94 | 15.05 | 94.69× |
| Inference replay ×1,000 | 1,380.54 | 4.31 | 320.30× |

Single calls regressed. Hardware loops avoid host intervention between iterations. The 2,137 captured values match across the simulator and both FPGA versions. CPU timing includes Python submissions and IPC to the C++ simulator. Native CPU performance remains unmeasured.

The 50 MHz image uses 3,448 ALMs, 141 RAM blocks and 5 DSPs. [Timing](tinytorch-xpu/data/v03/v03.sta.summary) and [resource summaries](tinytorch-xpu/data/v03/v03.fit.summary) are included. Local DMA connects two on-chip memories. The AXI slave has simulation coverage only. ARM Linux and external DDR DMA remain unverified.

For hardware builds read [XPU-0 prerequisites](xpu0/README.md) and [the v0.3 procedure](tinytorch-xpu/QUEUE.md). Programming scripts assume a dedicated board with the HPS halted. Do not use them against a running OS. Raw Quartus build trees, programming images and machine-specific logs are kept outside version control.

---

## Earlier TinyGPT and Qwen designs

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
