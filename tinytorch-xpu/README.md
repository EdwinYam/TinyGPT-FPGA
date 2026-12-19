# TinyTorch-XPU

Start with [v0.3 queue and replay](QUEUE.md) and [measured results](RESULTS-v03.md).
For the previous persistent runtime see [v0.2](PERSISTENT.md). The original eager API is documented below.

## TinyTorch-XPU v0.1

A local, small TinyTorch-style Python frontend over the existing
[XPU C++ Runtime](../xpu0/runtime/README.md). It is an independent package,
not a fork of an upstream TinyTorch project. Run from this directory so the
local tinytorch package is selected. No RTL changes or device programming.

[Board measurements](RESULTS.md) · [Python example](demo.py) · [Benchmark](bench.py)

## Run

PowerShell 7, Python 3.12 and NumPy (tested with 2.3.5), MinGW g++.
The build script falls back to the ModelSim GCC supplied with Quartus 20.1.

    ./build.ps1
    python tests.py
    python demo.py cpu
    python bench.py
    python verify.py

The last command reads the archived measurements and ../xpu0/runtime/data/train.csv.
It needs only Python's standard library. On the dedicated DE1-SoC with
the XPU-0 bitstream loaded and idle, use Quartus 20.1 System Console:

    python demo.py xpu
    python bench.py --board

Use exclusive board access. These two commands replace on-chip program and
tensor memory. The board benchmark replaces data/metrics.csv and data/outputs.csv.
It runs one CPU warm-up, three CPU samples and three board samples. Each sample
starts from the same weights to compare performance and reproducibility.

## Programming model

    from tinytorch import Tensor, nn, optim
    dev = "xpu"   # or "cpu"
    net = nn.Sequential(nn.Linear(3,2), nn.ReLU()).to(dev)
    opt = optim.SGD(net.parameters(), lr=0.125)
    x = Tensor([[1,0,0],[0,1,0]], device=dev)
    t = Tensor([[1,0],[0,1]], device=dev)
    opt.zero_grad()
    loss = nn.HalfSquaredError()(net(x), t)
    loss.backward()
    opt.step()
    print(net(x).numpy())

All inputs are two-dimensional. Linear is bias-free with [in,out] weights.
The frontend builds a lazy DAG and reverse-mode vector-Jacobian products in
Python. A scalar backward() call schedules uncached forward work, loss and
gradients in one submission. Calling numpy(), raw() or item() first forces
earlier materialization. The benchmark defers materialization to backward().
retain_grad() keeps an intermediate's gradient. Shared paths add gradients;
zero_grad clears parameters between updates. step() computes SCALE then SUB
on the selected backend, then replaces parameter snapshots. Build a fresh
graph after updates. No higher-order derivatives or implicit mixed-device
operations. General broadcasting and noncontiguous tensors are unsupported.

The compiler greedily assigns eight SRAM banks, inserts COPY to resolve two
inputs on one bank and rejects capacity overflow. A matrix instruction goes
to stream 0, vector instructions to stream 1. The XPU-0 in-order bank
scoreboard serializes dependencies. All intermediates remain live until
readback, so a launch must fit 128 KiB plus the per-bank and 255-command limits.
There is no silent CPU fallback. Matrix transposes are hardware flags.

The 64-bit Python host exchanges integer graphs with a 32-bit C++ worker
linked directly with runtime.cpp and transport.cpp. The CPU path invokes
Runtime(CPU) and its functional simulator. Runtime(DE1_SOC) starts System
Console and calls the existing board.tcl. Each submission uses a private
directory, copies all inputs, and reads back all results. Python holds
snapshots between launches. The optimizer arithmetic is device work but
parameters do not persist as live device allocations across submissions.

## Numerical contract

Inputs use nearest-even Q8.8 rounding and signed saturation. Device products
shift toward negative infinity. Each kernel saturates on store. See the
[XPU-0 ISA](../xpu0/ISA.md). HalfSquaredError computes
0.5 * SUM((prediction - target)^2), quantizing intermediate results.
The derivative graph uses ordinary arithmetic derivatives evaluated in Q8.8,
not derivatives of rounding and saturation. At zero ReLU has derivative zero.
The two gradient branches for a square are separately quantized before adding.
Loss measured in float from returned predictions can differ from a Q8.8 loss.
SGD is plain fixed-point SGD with no momentum or master copy.
