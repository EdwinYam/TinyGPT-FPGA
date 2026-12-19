# DE1-SoC Runtime v0.3 results

The programmed design uses JTAG, 50 MHz CLOCK_50 and local DMA. The HPS
route is experimental and was not used for these measurements. See
[QUEUE.md](QUEUE.md) for reproduction, API scope and register details.

## Matched comparison

Microseconds per graph, except cold startup. Single graph medians over
20 trials include all readbacks. Loop rows use five trials per batch size,
divided by repetitions. Each backend produces one final tensor snapshot per
batch. All three backends returned identical 2,137 Q8.8 elements across 65
cases. The training graph includes SGD and a post-update inference.
The CPU column measures the existing C++ functional simulator through Python.

| Workload | v0.2 FPGA | v0.3 FPGA | ratio | CPU simulator |
|---|---:|---:|---:|---:|
| Cold first training result, seconds | 8.676 | 8.935 | 0.97× | 0.371 |
| Training single | 9341.4 | 11512.2 | 0.81× | 286.45 |
| Training ×100 | 1598.335 | 90.456 | 17.67× | 102.523 |
| Training ×1000 | 1424.9363 | 15.048 | 94.69× | 97.0593 |
| Inference single | 1908.25 | 4054.3 | 0.47× | 145.9 |
| Inference ×100 | 1369.147 | 37.692 | 36.32× | 95.338 |
| Inference ×1000 | 1380.5421 | 4.3102 | 320.30× | 100.1452 |

Single graph latency missed the 759 and 215 µs targets. Relative to the
older published 7590.55 and 2148.2 µs single baselines, the single ratios
are 0.66× and 0.53×. The 35× and 14× stretch goals are met only for
amortized replay at 1000. CPU absolute timings vary with host load.

One warm training graph took 294 core cycles (5.88 µs), with median
2030.05 µs submission and 9481.8 µs collection. For inference the numbers
were 42 cycles (0.84 µs), 1469.1 µs and 2591 µs. Medians are independent.
Even the doorbell submission path alone exceeds the end-to-end budget.
Host-visible latency is dominated by transport and readback. A single
16-entry ring batch measured 1263.85 and 871.625 µs per graph. Four
individual publishes with one drain measured 4107.875 and 2640 µs per
graph. These are single observations. The main speedup comes from the
hardware loop. There is one host fence per batch. At 1000 repetitions the
median fence polled 12 times for training and twice for inference.

## Hardware

| Resource | XPU-0 | Queue image |
|---|---:|---:|
| ALMs | 1576 | 3448 |
| Registers | 1527 | 5419 |
| RAM blocks | 133 | 141 |
| Memory bits | 1081856 | 1147392 |
| DSP blocks | 5 | 5 |

Worst CLOCK_50 setup slack +5.842 ns and hold +0.131 ns. At 8192 bytes
the staging-to-SRAM and reverse transfers each took 8193 service cycles,
49.994 MB/s decimal. Median host roundtrip with staging clear and verification
readback took 947.996 ms. DMA tests used 64, 1024 and 4096 16-bit elements,
three roundtrips each. Training and inference use preloaded resident SRAM,
not DMA for each launch.

## Evidence

[Measurements](data/v03/metrics.csv), [matched baseline](data/v03/baseline.csv),
[CPU and FPGA snapshots](data/v03/outputs.json), [v0.2 snapshots](data/v03/baseline.json),
[DMA results](data/v03/dma.csv), [timing](data/v03/v03.sta.summary),
[Fitter](data/v03/v03.fit.summary) and the [image digest](data/v03/sof.sha256)
are versioned. The original DMA harness needed a Python cleanup fix.
DMA was rerun separately on the same image. The full HPS DDR generation
failed during Nios II make. AXI slave simulation passed. Full tool logs and
bitstreams remain local.
