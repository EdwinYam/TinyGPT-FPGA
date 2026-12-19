# D6 paired tensor/vector scheduling

[Measurement report](RESULTS.md) · [ISA and memory model](ISA.md) · [D4 counter ABI](../d4/README.md)

D6 extends D5 with one dependent vector operation per paired GEMV. A single
clock domain and the D5 MAC array are retained. The companion ROM selects
which successors can run asynchronously. Three group bits at byte address
0x84 control scheduling while idle. Values 0, 5, 2 and 7 run serial,
residual-only, SwiGLU-only and all three edges. Reset selects 7.
The batch-2 signature at 0x2000 remains unchanged. Identify D6 separately
at 0x1100. This is a compiled Qwen workload, not a general TinyTorch device.

## Reproduce

PowerShell 7, Python 3.10+, Quartus Lite 20.1. From d6, use ../d3 ROMs,
../d4/build/bridge and ramip, and a verified D5 image in ../d5/build.
For new installations see ../d3/SETUP.md, ../d4/README.md and ../d5/README.md.
Use a fresh build directory if replacing generated IP.

    python isa.py
    ./build.ps1
    cd build
    vlib work
    vlog -sv dec128.sv context128.sv shared128.sv ovec.sv async_queue.sv ../test_schedule.sv
    vsim -c test_schedule -do "run -all; quit -f"
    cd ..

The ModelSim test enters at each paired GEMV with initialized scratch,
vectors and synthetic weights, and introduces random return gaps. It checks
the final scratch and peak reduction, conflicts, stores and joins. It does
not use the real DDR controller. The fastmap padding warning is inherited.

Only on the dedicated DE1-SoC with ARM halted, initialized DDR, D3 outgptq
and embedding resident and the two KV regions reserved. Programming replaces
the volatile FPGA image. Captures overwrite the corresponding data files.
Archive earlier captures before repeating. Omit -Program if the target is
already resident. Do not run against a live OS.

    ./measure.ps1 -Baseline -Program
    ./measure.ps1 -Program
    python analyze.py

Offline validation only needs analyze.py and data/. The analyzer rewrites
summary.csv and latency.csv. In latency.csv each pair has a shared step time
reported once for each seed. The first interval measures internal first-token
compute. Positions 1–127 include one restart cycle. The host reads completed
IDs together. Wall timing excludes programming, weight upload, configuration
and diagnostic reads. The test fixes length using bit 30 in the D5 command.
