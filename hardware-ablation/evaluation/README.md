# TinyGPT evaluation v1

Use the Lab 4 Python environment and Intel FPGA Lite 20.1 from the Lab 4 directory. Generate each candidate in its own directory under `hardware-ablation/build/` with the normal Quartus project, `rtl/`, and `inference_rom/`.

```powershell
$py = '.\tinygpt\.venv\Scripts\python.exe'
$eval = '.\hardware-ablation\evaluate.py'
& $py $eval --doctor
& $py $eval combined32_crossrow --hypothesis 'Cross-row GEMV reduces core cycles at fixed 32 lanes.'
& $py $eval combined32_crossrow --fit --hypothesis 'Cross-row GEMV also meets the board clock.'
& $py $eval combined32_crossrow --board --hypothesis 'The 32 FPGA cycle counts match ModelSim.'
```

Each command creates a new evidence directory under `evaluation/runs/`. Use `--out <new-directory>` to name it. The runner snapshots both designs. Keep `combined32` as the historical anchor. Use `--baseline combined32_crossrow` for an incremental comparison and identify that comparator when citing results.

## Measurement contract

- V1 fixes 32 prompt/profile pairs, 24 golden output bytes per request, and the 50 MHz clock. Keep the fixture and reference manifest versioned if the workload, clock or expected behavior changes.
- First-character time runs from accepted start to first `char_valid`. Decode averages the following 23 inter-token intervals. Total cycles run from accepted start to `done`. Milliseconds are cycles divided by 50,000. Manual entry and the display are outside the timed region.
- The common benchmark reads public core ports, so a change to internal state names does not alter the measurement. Use a separate phase trace to explain where a bottleneck moved.
- Both builds check all 768 output bytes. Five alternating runs of standard-profile `Once` confirm cycle repeatability. The harness fails on wrong output, missing requests or inconsistent accounting.
- `--fit` runs fresh full Quartus builds for both snapshots. The report includes ALM, DSP, M10K, Fmax and worst CLOCK_50 setup/hold slack. Either negative slack fails the 50 MHz gate.
- To avoid compiling the fixed anchor again, pass `--reuse-baseline-fit <previous-v1-run>` with `--fit` or `--board`. The runner requires a passing prior evaluation, checks snapshot hashes, Quartus version, and the bitstream and timing artifacts, and records the source run. The candidate still gets a fresh fit.
- `--board` includes fit and requires authorization to temporarily configure the connected DE1-SoC. It programs each version once both pass timing, verifies all 32 outputs and FPGA total cycle counts, then loads the verified Lab 4 bitstream and checks `Once` at 191,667 cycles. First-character and per-token timings come from RTL because the JTAG probe exposes total cycles.
- Read `status.json` for the stages requested and actually verified. Exit 0 applies to the requested stages. If a board run is interrupted, check the restore verdict and the JTAG lock before another board run.

## Evidence

| File | Content |
|---|---|
| `manifest.json` | Hypothesis, reference names, clock, fixture and snapshot SHA-256 |
| `requests.csv`, `comparison.csv` | Absolute request metrics and paired deltas |
| `tokens.csv`, `context.csv` | Token intervals and matched decode means by context |
| `repeats.csv` | Five paired standard-profile `Once` results |
| `quartus.json` | Optional post-fit metrics and bitstream hashes |
| `logs/` | ModelSim, Quartus and optional programming/readback/restore logs |
| `REPORT.md`, `status.json` | Summary and stage verdicts |

[Pstack benchmark checklist](https://github.com/backnotprop/pstack/blob/main/skills/benchmark-checklist/SKILL.md) · [Explain the Number](https://github.com/backnotprop/pstack/blob/main/skills/principle-explain-the-number/SKILL.md)
