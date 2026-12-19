# D4 hardware profiler

D3 DDR128 at 110 MHz, integrated revision 02b171d. D4 generates instrumented
copies in build/ and keeps the original datapath and legacy addresses.
See [measured results](RESULTS.md) and the raw captures in data/.

## Reproduce

Use PowerShell 7 and Quartus Lite 20.1 on Windows. From this directory, pass
the parent of a d3 directory containing the matching generated bridge and ramip
trees described in ../d3/SETUP.md. build/ caches both trees. Use a fresh
build directory if IP changes. The source RTL and ROMs come from ../d3.

    ./build.ps1 -Lab (Resolve-Path ..).Path
    vlib work
    vlog -sv test_profiler.sv
    vsim -c test_profiler -do "run -all; quit -f"

Only on the dedicated DE1-SoC with ARM halted, DDR initialized and D3
outgptq + embedding resident, run the following. Programming replaces the
volatile FPGA image and inference overwrites the D3 KV region. Do not run
against a live OS. The preflight checks 18 weight samples, not the whole model.
Without -Program the capture requires an already loaded D4. Capture replaces
data/counters.csv and data/results.csv. Archive them first to keep a run.

    ./measure.ps1 -Program
    python analyze.py

Offline validation needs Python 3.10+ and ../d3/kv128/run0.csv only alongside
this directory. metrics.csv is derived. Each line of the analyzer summary after
the throughput lines gives a label, mean per token across three autonomous
commands (metadata and derived rates remain per command), and replay positions
0 and 127. Reference comparisons cover token, maximum score and vocabulary
checksum, not floating-point accuracy. Do not add profiling reads to wall time.

## Counter ABI for a future XPU

Read 64 little-endian 32-bit words at byte address 0x1000 + 4*i via the
JTAG Avalon master. Word zero must be 0x44340001. The accepted decoder
start command resets counters. One registered sample stage isolates counters.
Wait at least two core clocks after idle before reading. No atomic live reads.
Counts accumulate across internal restarts, wrap modulo 2^32 and are stable
until the next command. Use beats instead of byte counters to avoid overflow.
No per-event timestamp trace. Each invocation is limited to 128 positions.

| Words | Meaning |
| --- | --- |
| 1–2 | Active cycles excluding RESTART, completed tokens |
| 3–7 | DDR read return beats, accepted writes, accepted read bursts, blocked read and write request cycles |
| 8–11 | MAT + TAIL cycles, returned matrix beats, no return while beats remain, W4×A16 issue pulses (128 lanes) |
| 12–15 | ATT cycles, KV returns, DOT/SUM issues (32 lanes), KV read state cycles |
| 16–19 | LOAD cycles and returns, STREAM cycles, WAITDIV cycles |
| 20–24 | Disjoint cycles for embedding, attention block incl. layer page load and projections, MLP incl. residual, final normalization/control incl. HALT, LM head |
| 25–27 | LM head, MLP and Q/K/V/O matrix return beats including scales and padding |
| 28–31 | Restart cycles, tail, matrix cycles with outstanding reads but no return, scale beats |
| 32–39 | Matrix cycles for gate, up, down, Q, K, V, O and KV fetch cycles without data (last word) |
| 40–63 | Layers 0–23 inclusive of attention block and MLP |

DDR beats are 32 bytes. Reads are bursts of 16, writes single. Blocked
requests may overlap useful returns. Gaps can overlap pipeline activity.
Only words 20–24 partition active time. Issue density measures accepted
work at the MAC input, not DSP occupancy or energy. PC classification is
specific to fastprog.hex. Port to a new ISA by mapping events to instruction
tags and preserving units, version, command boundaries and validation checks.
