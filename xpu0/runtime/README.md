# XPU Runtime v0.1

A C++ command-buffer API for [XPU-0](../README.md). One application can use
the functional simulator or submit the same instructions to the DE1-SoC.
No RTL or programming operation is performed here. This API is not CUDA
binary compatible and does not register a TinyTorch device.

## Run

From this directory in PowerShell 7:

    ./build.ps1
    ./test-board.ps1

The first builds and tests the simulator. The second rebuilds, runs host
checks and submits four launches to the existing idle XPU-0 via System
Console. It checks every requested value against the CPU and the training
results against ../data/outputs.csv. No reprogramming. The Tcl bridge
checks device ID and idle state before any writes. Tool location is pinned
to Quartus Lite 20.1 on Windows. Run only one application at a time from
this directory. build/ contains transient files. The MinGW linker bundled
with ModelSim emits an aligncomm warning. CPU-only build with modern g++:

    g++ -std=c++17 -O2 runtime.cpp transport.cpp demo.cpp -o demo
    ./demo

## Minimal application

    #include "runtime.hpp"
    using namespace xpu;
    int main() {
        Runtime dev(DE1_SOC); // or CPU
        int16_t x[] = {256, -128}, w[] = {128, 256}, y[1];
        Buffer X=dev.xpuMalloc(sizeof x), W=dev.xpuMalloc(sizeof w);
        Buffer Y=dev.xpuMalloc(sizeof y);
        dev.xpuMemcpy(X,x,sizeof x);
        dev.xpuMemcpy(W,w,sizeof w);
        dev.xpuGemm(X,W,Y,1,2,1);
        dev.xpuMemcpy(y,Y,sizeof y); // drains pending work
        return y[0]!=0;
    }

Link your application with runtime.cpp and transport.cpp. Start in runtime/
after build.ps1 has created build/ and tmp/. For a full example see
[demo.cpp](demo.cpp), including a manually constructed backward graph.

## Contract

* xpuMalloc takes nonzero even bytes, at most 16384. Allocations are
  contiguous first-fit ranges within the least occupied suitable bank, or
  the explicitly requested bank. Allocations are not automatically migrated.
  Different operands must occupy distinct banks. Device addresses are
  element addresses. Buffer IDs detect stale and foreign handles.
* xpuMemcpy overloads take bytes, copy a prefix, and synchronize earlier
  work. Values are signed Q8.8. Upload stages host values; download copies
  from the last successful snapshot. An allocation starts undefined.
  xpuFree drains and invalidates its handle. A Runtime owns its buffers.
  Destruction discards unsubmitted commands without an implicit launch.
* xpuGemm accepts M,K,N, layout flags and stream. xpuVector supports ADD,
  SUB, MUL, COPY, SUM, RELU and RELU_GRAD. Use Buffer() for absent B.
  xpuScale takes the raw signed Q8.8 scalar. See [ISA](../ISA.md) for
  saturation, transpose and reduction rules.
* Eight logical streams share one in-order hardware queue. Commands within
  one stream are ordered. The compiler uses an implicit event only when
  the previous command is on a different engine with disjoint banks.
  Same-engine work and bank hazards already serialize in hardware.
  xpuRecordEvent attaches a signal to the stream's last queued instruction.
  xpuWaitEvent makes the next instruction in that stream wait. Event IDs
  expire at synchronization or cancel. There are eight publication bits
  per launch including automatic ones. Up to 255 operations plus HALT.
  Exceeding capacity throws. Split the program and recreate dependencies
  at the next boundary. A wait without a consumer must be consumed or cancelled.
* xpuSynchronize is blocking. cancel discards queued work; it cannot
  interrupt an active device. This implementation is single-threaded.
  The FPGA backend serializes all initialized input ranges, uploads an
  instruction image, polls, and reads all modified ranges. A new snapshot
  is committed only after full response validation. No simulator fallback.
  Reusing weights across calls is transparent to the application, but the
  transport uploads them again. This costs substantial JTAG time.
* profile() returns the previous nonempty submission. cycles, parallel,
  busyOverlap and stalls are hardware-only and zero in the functional model.
  The board cycle counts exclude compilation, host transfers and System
  Console startup. They are not end-to-end application timings.
