# TinyTorch-XPU v0.3 asynchronous hardware queue

## Reproduce on the dedicated DE1-SoC

Use the existing XPU-0 JTAG bridge build and Quartus Lite 20.1. Work in
tinytorch-xpu. The build copies the existing XPU core into build/v03m,
adds an entry PC, explicit bank RAM and observation wires there, and leaves v0.2 sources
and its bitstream intact. If xpu0/build/bridge is absent, build XPU-0 first.

    ./build-v02.ps1
    ./build-v03.ps1
    python queue_trace.py
    ./test-v03.ps1
    ./program-v03.ps1
    python queue_bench.py
    ./compare-v03.ps1
    python queue_verify.py

The programming script is for the existing halted HPS lab setup. It checks
the JTAG chain, compilation, slack and simulation, disables the unused
SDRAM fabric port using the existing board procedure and programs volatile
FPGA configuration only. To use v0.2 again restore the original XPU-0 image.
Use one producer, one session and no other masters accessing the same SRAM.
The original v0.2 and v0.3 images share the core ID. Check queue ID before
using the v0.3 transport.

## API

    from resident_demo import trace
    from tinytorch.graph_queue import GraphQueue

    with GraphQueue() as s:
        trace(s)
        s.submit(True, 100)
        s.submit(False, 1)
        values, polls, completions = s.collect(False)
        print(values['pred'] / 256, completions)

C++ allocates banked tensor slots and compiles two graph programs via the
v0.2 worker. Both must fit in 256 instructions combined. Upload once when
tracing. The Python queue front end publishes descriptors and a tail via
the persistent link. submit waits for transport acceptance, never reads
device completion. collect drains all outstanding descriptors and reads the
requested **final** SRAM snapshot only. Its mode must match the last graph.
Close drains pending work. There is no per-submission output history.
The fixed shape, Q8.8, bank assignment and parameter commit rules from
PERSISTENT.md still apply. A new session captures new inputs.

## Register map

All addresses are byte offsets. Only aligned 32-bit device accesses.
The single producer must finish writing each descriptor before ringing the
doorbell. A slot stays owned until the corresponding completion is consumed.

| Offset | Function |
|---|---|
| 0x1000 | 4 KiB instruction store |
| 0x2000 | ID 0x58505533 |
| 0x2004 | SQ tail doorbell |
| 0x2008 | hardware completion producer |
| 0x200c | host completion acknowledgement |
| 0x2010 | sticky credit error, 1 overflow or 2 invalid acknowledgement |
| 0x2100 | 16 descriptors, 16 bytes each |
| 0x2200 | 16 completion records, 16 bytes each |
| 0x8000 | 4096 staging elements, low 16 bits per word |
| 0x40000 | 65536 resident tensor elements, low 16 bits per word |

Pointers wrap modulo 32, slots modulo 16. At most 16 unacknowledged entries.
Ring.publish accepts a list of four-word descriptors. Graph descriptors
are [entry_pc << 8, repeats, 0, 0]. DMA uses [direction, 1, element_base,
element_count], direction 1 staging to tensor or 2 tensor to staging.
Counts range from 1 to 4096. Upload code or access staging and tensors only
while idle. Operations execute in order with no DMA/compute overlap.
Each CQ record holds sequence, status, service cycles and either aggregate
core cycles or transferred elements. Status 256 indicates a malformed
descriptor. Nonzero core errors stop that descriptor. Later queued work
can still run. Counters are 32-bit. Service cycles exclude SQ dequeue and
CQ retirement. The hardware loop is autonomous between repetitions.

## Benchmark boundaries

compare-v03.ps1 temporarily restores XPU-0, runs the same 65 cases on
v0.2, then programs v0.3 again. The verifier reports both matched and
archived comparisons. Only matched ratios compare equal readback policies.
The benchmark runs a continuous training trajectory then inference. Same
4x3 input, 3x2 weights, ReLU, half squared error and SGD. The first result
includes startup, trace, upload, execution and readback. Warm single calls
include submission, fence and reconstruction of all 57 training or 8
inference values. Twenty trials per mode. Five trials each of 100 and
1000 repetitions use one final readback per batch. Ring submits 16 single
descriptors under one doorbell. Async uses four separate doorbells then
one fence. Core cycles verify iteration counts even if loss rounds to zero.
CPU reference executes each graph via the C++ simulator and skips intermediate
readbacks. CPU queueing uses the Python executor; it is not a hardware loop.
Noncore time includes USB, JTAG, Tcl, queue service and Python. Submission
time includes transport and can overlap device work. Neither is pure CPU time.

The DMA test runs after graph testing. It writes staging, copies into the
last 4096 SRAM elements, clears staging, copies back and compares every word.
Local throughput uses payload bytes divided by measured DMA service time
at 50 MHz. The separate round-trip timer includes JTAG and clearing.
This engine does not access external DDR or host memory.

## Optional HPS route

build-hps-v03.ps1 derives the Lightweight AXI hard interface from the existing
DE1-SoC HPS configuration. Full Qsys DDR sequencer generation fails in this
Windows installation at Nios II make. Preserve generate.log for diagnosis.
Like the lab DDR probe, hps_top.sv instantiates only the generated
hps_queue_ARM_A9_HPS_fpga_interfaces and leaves F2SDRAM inactive. It uses
lw_slave.sv directly. The optional generated Avalon subsystem is unused.
wrap-hps-v03.ps1 checks RTL syntax and simulates the AXI slave, including
backpressure, response IDs and invalid bursts. This route has no fitted
image or ARM hardware measurements. It requires an SPL-managed setup with
the lightweight bridge enabled and an exclusive uncached UIO map of the
first 512 KiB. The JTAG test image does not expose that interface.

On ARM Linux build the worker and MMIO primitives from tinytorch-xpu.

    mkdir -p build
    g++ -O2 ../xpu0/runtime/runtime.cpp ../xpu0/runtime/transport.cpp persistent/worker.cpp -o build/resident
    g++ -shared -fPIC -O2 queue/mmio.cpp -o build/mmio.so

Use tinytorch.uio.HpsQueue with the assigned /dev/uioN path in place of
GraphQueue. ARM Linux transport is untested. Do not run the halted-board
JTAG programming procedure against a running Linux system.
