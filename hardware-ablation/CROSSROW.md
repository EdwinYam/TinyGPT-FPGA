# Cross-row GEMV scheduling

The baseline and candidate use the same 32 MAC lanes, ROM images, arithmetic, and 50 MHz constraint. All 32 requests matched the fixed-point golden outputs in both ModelSim runs. The cycle savings all occurred in GEMV, with the same number of issued tiles.

| Prompt | Version | First cycles | Subsequent cycles/token | Total cycles | Total ms at 50 MHz |
|---|---|---:|---:|---:|---:|
| Once | base | 6,361 | 5,062.00 | 122,787 | 2.456 |
| Once | crossrow | 4,273 | 3,829.00 | 92,340 | 1.847 |
| AAAAAAAAAAAAAAAA | base | 15,637 | 5,878.00 | 150,831 | 3.017 |
| AAAAAAAAAAAAAAAA | crossrow | 10,129 | 4,645.00 | 116,964 | 2.339 |

Total cycle reduction across 32 requests: 22.5–25.0% (mean 23.7%).

| Version | ALM | DSP | M10K | Worst setup / hold at 50 MHz |
|---|---:|---:|---:|---:|
| base | 5,212 | 27 | 95 | +1.160 / +0.123 ns |
| crossrow | 9,499 | 27 | 94 | +1.136 / +0.118 ns |

Five alternating ModelSim repeats of standard-profile Once:

- 32-lane stack: median 122,787 cycles, range 122,787–122,787.
- Cross-row GEMV: median 92,340 cycles, range 92,340–92,340.

The DE1-SoC matched all 32 end-to-end core cycle counts and all 768 output bytes. [JTAG evidence](crossrow-board/logs/combined32_crossrow-board-readback.log)

First-character and per-token timing are RTL measurements. The JTAG probe reports total core cycles. All times exclude manual prompt entry and display playback.

[All 32 comparisons](crossrow-results.csv) · [Baseline transcript](logs/rowpipe_baseline-full.log) · [Candidate transcript](logs/combined32_crossrow-full.log)

[Variant builder](build_crossrow.py) · [Test and synthesis runner](run_study.py) · [Alternating repeats](repeat_crossrow.py)
