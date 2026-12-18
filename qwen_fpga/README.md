# Qwen2.5-0.5B-Instruct on DE1-SoC

Milestone 1 covers the integer dot products of model.layers.0.self_attn.q_proj.weight.
No HPS, firmware or CPU in the datapath. board.sof is a volatile JTAG image.

Run from this folder with PowerShell 7 and ModelSim on PATH.
The generated hex files are included. To regenerate them in a fresh PowerShell process run ./prepare.ps1.
The script fetches the BF16 tensor via HTTP ranges, quantizes per output row
(round to nearest even, symmetric -7..7), and creates offline test references.
The reference calculation is for simulation only.

    vlib work
    vlog -sv qdot.sv tb.sv
    vsim -c work.tb -do "run -all; quit -f"

Expect PASS 896 rows / 802816 products. The synthetic activation at
index i is ((73*i+19) mod 256)-128. The test inserts idle cycles.
weights.hex contains 112 little-lane-order 32-bit words per row.
scale.hex contains one unsigned Q8.24 scale per row. The RTL currently
returns unscaled signed sums. Scaling, Q bias, real hidden states and
the other model operations remain to be implemented.


## Hardware test

Use PowerShell 7 with the DE1-SoC as cable 1 and FPGA at chain index 2.

    ./run.ps1 -Compile -Program
    ./run.ps1 -Program
    ./run.ps1

The first command rebuilds, programs volatile FPGA SRAM and benchmarks.
The second skips rebuilding. The third retests the loaded image.
Use system-console --script=bulk.tcl for three binary transfers only.
The bridge is Intel Platform Designer IP. The datapath uses CLOCK_50.
Each valid word gives eight products. The final accepted word of a row
leads to done three cycles later. No external SDRAM is needed.

Avalon byte offsets
- 0x00 read ID 0x5157454E, write to clear counters and reset the core
- 0x04 accepted words, 0x08 completed rows, 0x0C word sum modulo 2^32
- 0x10 elapsed 50 MHz cycles from first through last received word
- 0x1000 read 896 signed int32 dot products
- 0x100000 write 401408 bytes in order using aligned full words

Host time covers the Tcl writes including list slicing or binary file I/O.
It excludes starting System Console, resetting, reading results and checking.
FPGA time includes gaps between writes, excludes final pipeline drain.
MB/s uses decimal MB. fpga.hex holds the last hardware readback.
