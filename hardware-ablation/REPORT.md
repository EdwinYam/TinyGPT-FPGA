# TinyGPT hardware ablation on DE1-SoC

Five independent changes were compared with the same 16-lane baseline. The model checkpoints, fixed-point operations, 24-character output length, 50 MHz constraint, board top level, compiler version and existing project assignments were held constant. Each FPGA variant was built in a separate directory with one fitter run at the project default seed.

| Variant | Change relative to baseline |
|---|---|
| Baseline | 16 lanes, a fetch and send per GEMV tile, serial divider, and separate KV fetch and add states |
| GEMV prefetch | Retain 16 lanes and issue the next synchronous weight ROM read while the current tile enters the MAC. The first tile of each row still needs a fetch |
| 32 lanes | Widen the signed INT8 MAC and tile datapath to 32 products, repack weights into 256-bit ROM words, and retain the original fetch/send schedule |
| Two divider steps | Execute two restoring division steps per clock with the same quotient truncation and output width |
| KV prefetch | Overlap synchronous KV reads with the current Q·K or weighted-V accumulation. The first read of each scan and the softmax exponent schedule are unchanged |
| Registered MAC reduction | Register the tile sum before the row accumulator and add one cycle to the row result handshake |

## Inference latency

The table uses standard-profile `Once` for the first five numeric columns and a 16-character prompt for the last column. ModelSim also measured `the` and both profiles. The profiles had identical cycle counts for each matched prompt across all six variants.

| Variant | Prompt cache cycles | First character cycles | Mean decode cycles/token | Total cycles | Total ms at 50 MHz | 16-char total cycles |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 3,588 | 9,047 | 7,940 | 191,667 | 3.833 | 240,447 |
| GEMV prefetch (16 lanes) | 3,204 | 8,151 | 7,332 | 176,787 | 3.536 | 224,415 |
| 32 lanes | 2,820 | 7,447 | 6,916 | 166,515 | 3.330 | 212,991 |
| Two divider steps | 3,588 | 8,279 | 7,172 | 173,235 | 3.465 | 222,015 |
| KV prefetch | 3,588 | 8,825 | 6,950 | 168,675 | 3.373 | 199,023 |
| Registered MAC reduction | 3,972 | 9,751 | 8,356 | 201,939 | 4.039 | 251,871 |

Prompt cache cycles run from the clock edge that accepts start to the edge that finishes the prompt's first-pass K/V projection, before the first attention scan. First-character latency runs from the same start edge to the first char_valid. Decode cycles/token are the mean of the 23 intervals between emitted characters. Each ASCII character is one token. The measurements exclude switch entry and the marquee.

## Quartus area and timing

Quartus Prime Lite 20.1.1 fitted the full board design. Area comes from the Fitter. Fmax and the first two slack values use the Slow 1100 mV 85 °C CLOCK_50 model. Worst setup and hold cover all reported CLOCK_50 timing models.

| Variant | ALMs | DSP blocks | M10Ks | Setup ns | Hold ns | Worst setup/hold ns | Fmax MHz | CLOCK_50 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Baseline | 5,364 | 19 | 95 | +1.923 | +0.225 | +1.923 / +0.121 | 55.32 | PASS |
| GEMV prefetch (16 lanes) | 5,386 | 19 | 95 | +1.560 | +0.223 | +1.560 / +0.120 | 54.23 | PASS |
| 32 lanes | 5,171 | 27 | 95 | +1.383 | +0.221 | +1.267 / +0.122 | 53.71 | PASS |
| Two divider steps | 5,423 | 19 | 95 | +1.904 | +0.218 | +1.904 / +0.117 | 55.26 | PASS |
| KV prefetch | 5,363 | 19 | 95 | +2.600 | +0.226 | +2.512 / +0.120 | 57.47 | PASS |
| Registered MAC reduction | 5,361 | 19 | 95 | +4.573 | +0.218 | +4.573 / +0.119 | 64.82 | PASS |

## What the comparisons show

- Keeping 16 lanes, GEMV prefetch increased the fraction of GEMV cycles issuing a tile from 35.5% to 44.9% for Once. It reduced time to first character by 9.9% and mean decode cycles/token by 7.7%.
- Widening to 32 lanes reduced Once latency by 13.1% with +8 DSP blocks relative to baseline. It consumed fewer tile issues to process the same products. Its M10K count was 95 versus 95 in the baseline, and its ALM count was 5,171 versus 5,364.
- The two-step divider saved 18,432 cycles across 24 generated characters. The registered MAC added 10,272 cycles to Once. Relative to the baseline, the registered MAC Fmax moved from 55.32 to 64.82 MHz.
- At active context 39, baseline decode took 10,976 cycles and KV prefetch took 8,514. The first observed decode context where attention was the largest cycle group moved from 10 to 19 tokens with KV prefetch. Baseline attention grows by 132 cycles per additional context token, while KV prefetch grows by 68. These slopes can be checked in the per-context CSV.
- KV prefetch overtakes 32 lanes at active context 17 in per-token decode cycles. This comparison holds input length and current decode context constant across the two variants.
- GEMV prefetch brings the crossover forward to context 6 because it reduces GEMV work while attention stays constant in cycles at a matched context. The crossover identifies the largest of GEMV, attention and all remaining work grouped together. Measurements cover decode contexts 4–39 rather than the full 64-position storage capacity.

[Context plot](decode_context.pdf) · [Request-level results](summary.csv) · [Per-token data](tokens.csv) · [Context averages](decode_by_context.csv)

Post-fit resource and timing evidence is available for each build.

- Baseline [Fitter](build/baseline/inference_output/tinygpt_de1.fit.summary) · [TimeQuest](build/baseline/inference_output/tinygpt_de1.sta.summary) · [ModelSim regression](logs/baseline-full.log)
- GEMV prefetch (16 lanes) [Fitter](build/gemv_prefetch/inference_output/tinygpt_de1.fit.summary) · [TimeQuest](build/gemv_prefetch/inference_output/tinygpt_de1.sta.summary) · [ModelSim regression](logs/gemv_prefetch-full.log)
- 32 lanes [Fitter](build/lanes32/inference_output/tinygpt_de1.fit.summary) · [TimeQuest](build/lanes32/inference_output/tinygpt_de1.sta.summary) · [ModelSim regression](logs/lanes32-full.log)
- Two divider steps [Fitter](build/divider2/inference_output/tinygpt_de1.fit.summary) · [TimeQuest](build/divider2/inference_output/tinygpt_de1.sta.summary) · [ModelSim regression](logs/divider2-full.log)
- KV prefetch [Fitter](build/attention_prefetch/inference_output/tinygpt_de1.fit.summary) · [TimeQuest](build/attention_prefetch/inference_output/tinygpt_de1.sta.summary) · [ModelSim regression](logs/attention_prefetch-full.log)
- Registered MAC reduction [Fitter](build/mac_pipeline/inference_output/tinygpt_de1.fit.summary) · [TimeQuest](build/mac_pipeline/inference_output/tinygpt_de1.sta.summary) · [ModelSim regression](logs/mac_pipeline-full.log)

## Relation to 2026 inference hardware

AWS Trainium3SR and Cerebras/NVIDIA illustrate the value of analyzing prompt processing and token generation independently. Google TPU 8i Max illustrates the relationship between context length and the bandwidth needed to feed the computation. On TinyGPT, the analogous experiments measure on-chip weight and KV scheduling on one FPGA, with a fixed model and no claim of throughput comparability to the published systems.

- AWS, December 1, 2026. [Trainium3SR announcement](https://www.aboutamazon.com/news/aws/aws-trainium3sr-ai-inference-chip)
- Cerebras, December 1, 2026. [Cerebras and NVIDIA inference announcement](https://investors.cerebras.ai/node/7831/pdf#page=1)
- Google, November 9, 2026. [TPU 8i Max and TPU 8tx announcement](https://blog.google/innovation-and-ai/infrastructure-and-cloud/global-network/tpu-8i-max-and-8tx/)

## Reproduction

Run the scripts from this directory with Python 3.10 or later. The runners use the Windows Intel FPGA Lite 20.1 installation paths. 

1. Run `python build_variants.py` to copy the submission sources into six separate builds and apply the individual changes.
2. Run `python run_study.py profile`, then `python run_study.py full`. The profile measures 3 prompts × 2 model profiles × 24 output tokens per build. The full suite checks 32 continuations × 24 output tokens per build against the same fixed-point reference files.
3. Run `python run_study.py fit` to synthesize, place and route each design for the board.
4. Run `python summarize.py` to validate and export the CSVs. With Matplotlib installed, run `python plot_context.py` to regenerate the figure. Run `python write_report.py` to regenerate this report.

The build folders hold the RTL, simulation work and Quartus reports. Logs are preserved in the logs directory. Milliseconds are converted from ModelSim cycles at 50 MHz. Physical board measurements belong to the original Lab 4 baseline. All experimental builds are evaluated with RTL simulation and post-fit timing.
