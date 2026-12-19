# TinyTorch-XPU Runtime v0.2

DE1-SoC, existing XPU-0 at 50 MHz, Quartus Lite 20.1, Windows.
No RTL or bitstream changes. Run from tinytorch-xpu with NumPy installed
and exclusive use of the programmed board.

    ./build.ps1
    ./build-v02.ps1
    python tests.py
    python resident_demo.py cpu
    python resident_demo.py xpu
    python resident_bench.py --baseline
    python resident_verify.py

Omit --baseline to reuse data/v02/base_*.csv. Verification alone needs only
Python and the four CSV files. Each benchmark replaces results in data/v02.

## Measured host latency

The workload is the v0.1 batch of four, Linear(3,2), ReLU, half squared
error, backward, SGD at 0.125, then updated prediction. All 57 raw values
are returned for training and eight for inference. Times below are medians
in milliseconds from three fresh v0.1 runs and 20 warm v0.2 trials per case.

| Case | v0.1 FPGA | v0.2 FPGA | FPGA ratio | v0.1 simulator | v0.2 simulator |
|---|---:|---:|---:|---:|---:|
| Train + predict, reset six weights each trial | 26505.4585 | 9.52125 | 2783.82× | 357.8618 | 0.27810 |
| Train + predict, continue SGD | 26505.4585 | 7.59055 | 3491.90× | 357.8618 | 0.21775 |
| Inference | 8865.9054 | 2.14820 | 4127.13× | 100.1461 | 0.15480 |

The reset row controls for input values. Continuing SGD uses the same
baseline with evolving weights. Inference compares the v0.1 forward stage
to warm replay with final resident weights. v0.1 rebuilds graphs for training
and starts processes per stage. v0.2 wall_ms times submit through Future.result,
including JTAG and array reconstruction, excluding one-time setup. The first
training result including session creation and tracing took 8038.31 ms on
FPGA (3.30× over v0.1) and 55.036 ms on CPU. First FPGA launch alone took
119.0364 ms. Switching to inference uploaded 12 program words and took
2.7766 ms. No cold inference-only measurement was taken.

The FPGA executed 294 cycles (5.88 µs) per training replay versus
224 + 22 + 42 = 288 previously. Resident weight commit adds work.
Inference stayed at 42 cycles (0.84 µs). Most wall time remains outside
the core. These ratios measure host/runtime overhead for this small graph
and cannot predict Qwen performance. The simulator remains faster here.

## Execution contract

Use resident_demo.trace as a complete example. Within one Session,
backward(defer=True) and step(defer=True) construct expressions once.
The C++ worker allocates banked slots using the XPU runtime and emits
training and inference programs. COPY commits updates before inference.
Python owns a single ordered queue and the persistent System Console link.
Each replay issues one GO. No xpuSynchronize or host barriers occur between
operators. The background transport checks completion before fetching or
reusing SRAM. All 62 measured launches needed one status read each.
There is no guarantee of zero device synchronization or concurrent kernels.

Session.submit returns a Future. Use fetch=() to omit output transfers,
fetch=('weight',) for a weight snapshot, and feed={x: raw_int16_array}
to replace a leaf for this and subsequent launches. Python leaf objects
retain initial values. Shapes and placement are fixed for one session.
Close drains queued work. Reopening requires a fresh Session and trace.
Use one process at a time on the board.

The first launch uploaded 33 tensor elements and 92 program words.
All 20 continuing steps and 20 warm inference launches uploaded zero
tensor elements and zero code words. The first and reset cases match
the original computation. All 2,513 raw Q8.8 values match the persistent
C++ simulator, including predictions following four queued no-fetch steps.
Rounded loss can reach zero while residuals remain nonzero.
