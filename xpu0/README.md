# XPU-0 · Programmable Tensor Processor

[實板報告](RESULTS.md) · [ISA and memory ordering](ISA.md) · [C++ API](xpu.hpp) · [Example programs](examples.cpp)

XPU-0 is a small inference and training-kernel target for the DE1-SoC.
The 50 MHz image executes downloadable commands on one pipelined matrix MAC
and a separate elementwise/reduction pipeline. The scheduler can overlap
independent instructions while enforcing whole-bank ownership and events.
No RTL regeneration is required to change a program. D6 remains the separate
[Qwen performance baseline](../d6/RESULTS.md).

## Run a program

Use PowerShell 7 from the integrated repo's xpu0 directory. With the tested
XPU-0 image resident and host tools already built:

    ./run.ps1 -Image images/train.xpu

The script runs the functional simulator before launching the uploaded
program. It checks all requested results and error status over JTAG.
See build/outputs.csv for signed raw Q8.8 words and build/board.csv for
counters. These custom files are replaced on each run. The full suite is
stored separately in data/. To run without the FPGA:

    ./generate.ps1
    ./build/sim.exe images/train.xpu build/custom.bus
    python verify.py --sim-only

generate.ps1 compiles sim.cpp and examples.cpp using g++ on PATH or the
Quartus ModelSim MinGW toolchain. Both use a portable C++ subset compatible
with the installed GCC 4.2.1. Use an equivalent compiler on other platforms.
No Python packages are required. To check the archived hardware results
without building anything, run python verify.py with Python 3.10+.

## Creating programs

    using namespace xpu;
    Program p;
    p.gemm(ptr(0), ptr(1), ptr(2), 4, 3, 2, NORMAL, 0, 1);
    p.vec(RELU, ptr(2), 0, ptr(3), 4, 2, 1, 2);
    p.halt();

Use Simulator::upload for each raw signed input, run(p), then download.
For the board use the Job helper in examples.cpp to serialize a program,
its inputs and readback ranges. An image is whitespace-delimited text.
L address count values... initializes signed raw elements. R address count
requests verification after HALT. I w0 w1 w2 w3 appends one instruction
using decimal unsigned words. E code declares the expected error, default 0.
All loads are before launch and all reads after completion, regardless of
line placement. Use distinct filenames outside images/ for new programs.
The generated .bus files contain write, launch and compare records and are
used unchanged by ModelSim and System Console. Use trusted inputs only.

## Rebuild and board regression

Quartus Lite 20.1 and ModelSim on Windows, PowerShell 7. The RTL only uses
the JTAG Avalon master bridge generated from ../qwen_fpga/bridge.qsys.
build.ps1 copies the generated tree from ../d4/build/bridge on first use.
If missing, generate it from xpu0 with Intel tools on PATH:

    New-Item -Force -ItemType Directory build
    qsys-generate ../qwen_fpga/bridge.qsys --synthesis=VERILOG --output-directory=build/bridge

    ./generate.ps1
    ./test.ps1
    ./build.ps1
    ./measure.ps1 -Program
    python verify.py

The archived simulation text comes from the PASS lines of build/sim.log.
When changing the suite, update the expected counts and this file together.
The capture script replaces data/board.csv and data/outputs.csv. Archive
prior runs first. Without -Program, measure.ps1 expects XPU-0 resident.

Only program the dedicated board with HPS halted. Programming replaces the
volatile configuration, disables the FPGA-to-SDRAM ports and leaves them
disabled. XPU-0 does not use DDR or the HPS. Do not program a running OS.
To return to D6, follow its resident weights and DDR preflight and use the
[D6 programming path](../d6/README.md). That path also runs its benchmarks
and refreshes captures, so preserve archived data first.
