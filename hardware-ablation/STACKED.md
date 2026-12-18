# Stacked TinyGPT optimizations

The four stacked variants overlap GEMV weight reads with MAC issue, overlap attention KV reads with both dot-product and weighted-value accumulation, and perform two divider iterations per clock. The MAC pipeline register from the ablation is excluded because it added latency at the fixed 50 MHz board clock. The 64- and 128-lane variants zero-pad weights for the 32-element projections and use full tiles for the 128-element FFN down projection.

## ModelSim and post-fit results

All build variants use the same fixed-point references. Full regression checks 32 prompts across two model profiles per configuration. The table uses standard-profile Once. Timing is the worst reported CLOCK_50 setup/hold slack.

| Configuration | First cycles | Mean decode cycles/token | Total cycles | ms at 50 MHz | ALMs | DSP blocks | M10Ks | Setup/hold ns | Fmax MHz (slow 85 C) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 9,047 | 7,940 | 191,667 | 3.833 | 5,364 | 19 | 95 | +1.923 / +0.121 | 55.32 |
| combined16 | 7,161 | 5,574 | 135,363 | 2.707 | 5,437 | 19 | 95 | +1.802 / +0.122 | 55.13 |
| combined32 | 6,361 | 5,062 | 122,787 | 2.456 | 5,212 | 27 | 95 | +1.160 / +0.123 | 54.09 |
| combined64 | 6,297 | 4,998 | 121,251 | 2.425 | 5,377 | 43 | 121 | -1.785 / +0.120 | 45.90 |
| combined128 | 6,265 | 4,966 | 120,483 | 2.410 | 5,567 | 75 | 172 | -2.145 / +0.082 | 45.19 |

For a 16-character prompt, the 32-lane stack reduced total latency from 240,447 to 150,831 cycles (3.017 ms at 50 MHz). The 32-lane stack is the fastest configuration that met the fixed board clock. The 64- and 128-lane latencies shown at 50 MHz are cycle-to-time conversions for comparison. Both failed 50 MHz setup timing.

## Diminishing returns beyond 32 lanes

With full per-row weight prefetch, the feed-forward down projection uses 4, 2, then 1 tile per row at 32, 64, and 128 lanes. The 32-element projections all need one tile at those widths. For 32 down-projection rows per generated token and 24 tokens, the 32-to-64 step saves 1,536 cycles and the 64-to-128 step saves 768 cycles. Simulated cycles are included even for any configuration that does not meet 50 MHz timing.

## Board readback

The original 16-lane design passed 32 on-board checks in the Lab 4 submission. The table reports this session's JTAG evidence. When executed, the harness checks actual final FPGA cycle counters as well as output bytes. The probe exposes final request cycles, so first-character and per-token cycle measurements in this report come from ModelSim.
 
| Configuration | Board status | Once cycles |
|---|---|---:|
| baseline | 32 continuations passed | 191,667 |
| combined16 | 32 continuations passed | 135,363 |
| combined32 | 32 continuations passed | 122,787 |
| combined64 | Skipped: 50 MHz setup/hold failed | — |
| combined128 | Skipped: 50 MHz setup/hold failed | — |

## Reproduction

Run the following commands in this folder with Python 3.10 or later and the Intel FPGA Lite 20.1 installation.

1. Generate the independent builds using `python build_variants.py`.
2. Run `python run_study.py profile combined16 combined32 combined64 combined128`.
3. Run `python run_study.py full combined16 combined32 combined64 combined128`.
4. Run `python run_study.py fit combined16 combined32 combined64 combined128`.
5. For a board run, `python run_stacked_board.py` temporarily loads each variant that meets 50 MHz timing and restores the verified Lab 4 baseline. Run it only when the connected board is available for volatile reconfiguration.
6. Run `python summarize_stacks.py` to export the table and [CSV](stacked-summary.csv).
