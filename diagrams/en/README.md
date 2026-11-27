# TinyGPT on FPGA — Control and Datapath Diagrams

This English edition follows the dual-model SystemVerilog implementation. Read V1.1 for the overall behavior, V1.2–V1.7 to trace the individual controllers, and V2 to explain what the small circuits compute.

## V1 — High-level and module-level FSMs

| Figure | Scope | Machine style | Source |
| --- | --- | --- | --- |
| [V1.1 System overview](v1_01_system_moore.svg) · [PNG](v1_01_system_moore.png) | Panel modes and the autoregressive loop | UI modes shown as Moore states. Mode output is determined by the registered busy, done and paused flags | [Board wrapper](../../rtl/tinygpt_de1.sv) |
| [V1.2 Input, embedding and LayerNorm](v1_02_core_input_embedding_ln.svg) · [PNG](v1_02_core_input_embedding_ln.png) | Prompt capture, embedding reads, sum and variance passes, normalized feature writes | Core extended FSM, with Moore state controls and guarded, synchronous Mealy-style transfers | [Core](../../rtl/tinygpt_core.sv) |
| [V1.3 Quantization and GEMV scheduler](v1_03_core_gemv.svg) · [PNG](v1_03_core_gemv.png) | Activation preparation, tile loop, row loop and stage exits | Core extended FSM. tile_valid is Moore-style; row_valid and the tile/row tests select transitions | [Core](../../rtl/tinygpt_core.sv) |
| [V1.4 Causal attention](v1_04_core_attention.svg) · [PNG](v1_04_core_attention.png) | K scan, exponential weights, weighted V and divider handshake | Core extended FSM. Divider start is a Moore state output; guard conditions advance the scan | [Core](../../rtl/tinygpt_core.sv) |
| [V1.5 GELU, argmax and output](v1_05_core_output.svg) · [PNG](v1_05_core_output.png) | FFN nonlinear step, maximum logit update, emitted byte and feedback | Core extended FSM. EMIT produces a registered pulse; the old count decides whether to continue | [Core](../../rtl/tinygpt_core.sv) |
| [V1.6 MAC, divider and capture](v1_06_mac_divider_capture.svg) · [PNG](v1_06_mac_divider_capture.png) | Row accumulation, 48-step division and writing emitted bytes | MAC and capture are registered Mealy-style enable logic. Divider ready is Moore-style when the ready bit is counted as state | [MAC](../../rtl/gemv_mac16.sv) · [Divider](../../rtl/attention_divider.sv) |
| [V1.7 Button and marquee controllers](v1_07_keys_marquee.svg) · [PNG](v1_07_keys_marquee.png) | Debounce / press pulse and play / pause | Moore views derived from registered flags. Counters use guarded register transfers | [Board wrapper](../../rtl/tinygpt_de1.sv) · [Marquee](../../rtl/story_marquee.sv) |

**Reading the diagrams.** In the Moore view, state determines the control output. For Mealy-style transfers, an input or comparison also qualifies the action at the clock edge. A guarded transition alone does not make a Moore output Mealy. The 27-state core uses one state register with loop counters and stage registers. V1.2–V1.5 are views of that shared controller. Unconditional forward paths, loopbacks and exit guards are listed on the charts. The divider, MAC and display run on the same 50 MHz clock.

ROM reads, byte selection, adders and glyph translation are datapath operations. The optional JTAG wrapper synchronizes a request toggle, detects a new request and decodes append, start, pause or reset into the same board commands used by the keys.

## V2 — Small circuits and what they do

| Figure | What it explains |
| --- | --- |
| [V2.1 Activation and address preparation](v2_01_quantize_and_address.svg) · [PNG](v2_01_quantize_and_address.png) | Absolute value, running maximum, priority encoder, signed rounding/shifting, clamp, byte packing, tile selection and model ROM addressing |
| [V2.2 Inside the dot product](v2_02_lane_and_adder_tree.svg) · [PNG](v2_02_lane_and_adder_tree.png) | Fixed byte slices, signed 8×8 multipliers, mask MUXes, adder widths and sign extension |
| [V2.6 One lane and the adder tree, expanded](v2_06_lane_schematic.svg) · [PNG](v2_06_lane_schematic.png) | Wiring view of one lane and a worked example through the pairwise sums |
| [V2.3 Row accumulation and rescale](v2_03_accumulate_and_rescale.svg) · [PNG](v2_03_accumulate_and_rescale.png) | First-tile MUX, accumulator enable, last-tile output register, row_valid flip-flop, per-row scale, rounding and bias |
| [V2.4 Routing and argmax](v2_04_route_and_argmax.svg) · [PNG](v2_04_route_and_argmax.png) | Stage decoder, equivalent write DEMUX, Q/K/V destinations, residual adder and signed max comparison |
| [V2.5 Panel and seven-segment datapath](v2_05_keyboard_display.svg) · [PNG](v2_05_keyboard_display.png) | Synchronizer, stable-count filter, prompt and result write addresses, six byte MUXes, ASCII/hex decoders and frame MUX |

**Follow the worked example.** In V2.6, the first tile produces -4. In V2.3, the second tile contributes +9, so the row accumulator reaches +5. With the example per-row scale, activation shift and bias, the routed result is 8 in integer Q10 units. The numbers illustrate the circuit without relying on any particular trained weight.

## V3 — Algorithmic State Machine with Datapath

[V3 GEMV ASMD](v3_01_gemv_asmd.svg) · [PNG](v3_01_gemv_asmd.png). Rectangles represent states, diamonds represent predicates, and rounded green boxes show conditional register transfers. A decision and its attached transfers take place within the state’s clock interval. The next state starts on the following interval.

## Presenter walkthrough

1. **V1.1:** Show what a user sees from KEY1 to the scrolling result.
2. **V1.3:** Explain how the controller reuses a single MAC for every tile and row.
3. **V2.6 → V2.3:** Trace a negative product, the tile sum, the row sum and the bias-corrected value.
4. **V1.4 → V1.5:** Show where each output character comes from and how it becomes the next input.
5. **V3:** Use the ASMD when discussing which values update on a clock edge.
