# Qwen2.5-0.5B-Instruct, layer 0 on DE1-SoC

This is a two-position hardware fixture, not a general decoder. The ARM
initializes the DDR controller and stays halted. The FPGA owns all math.
The only runtime host commands select positions 0 then 1, poll counters
and copy results after completion. There is no CPU calculation between
the attention and MLP sublayers.

## Data path

* The official tokenizer vocabulary maps Hello to 9707 and the following
  space plus world to 1879. prepare0.ps1 converts these two original BF16
  embedding rows to Q16.16 ROM entries. This bypasses the INT4 embedding
  table in DDR. It also prepares layer-0 gamma, scale and bias ROMs, two
  positions of RoPE constants and a sigmoid table. The DDR matrices are
  from the resident q128 image. No projected activations are precomputed.
* The 64-command sequencer in layer0.sv runs pre-norm, Q/K/V, half-split
  RoPE, causal grouped-query attention, O, residual, pre-norm, gate/up,
  SwiGLU, down and final residual. There are 14 query heads, 2 KV heads
  and 64 channels per head. For position 0 the sole attention weight is 1.
  For position 1 the current weight is sigmoid(q dot (k1-k0)/8), exactly
  the two-logit softmax identity before fixed-point rounding. This is not
  a general softmax. Each invocation overwrites the one-entry KV history.
* vec0.sv uses fixed point Q16.16, a restoring integer square root and
  divider with epsilon 1e-6. Each activation vector uses dynamic absmax/127,
  signed INT8, a Q24 dequantization step and per-row Q24 weight scales.
  INT4 projections use the existing mac128.sv. The sigmoid LUT samples
  [-16,16) every 1/128, clamping outside the interval.
* The cycle counter excludes the JTAG start command and host readback.
  Columns of RUN in blockbench.log are round, position, total cycles,
  cumulative cycles through RoPE, GEMV-only cycles, cumulative cycles
  through the first residual. These counters overlap and must not be added.
* The 20,224 little-endian int32 words returned per token include the final
  896 words at offset 19328. Offsets 0, 896, 1792, 2688, 3584, 3712, 3840,
  4736, 5120, 6016, 6912, 7808, 8704, 13568, 18432 contain embedding,
  norm1, quantized input, Q, K, V, rotated Q, rotated K, attention, O,
  first residual, norm2, SwiGLU product, up projection and down projection.
  This is a final scratchpad snapshot, not a trace of every intermediate.

## Reproduction

From this folder use PowerShell 7 and Quartus 20.1. The dedicated board
must have initialized HPS DDR and the Q128 model already loaded (Q128.md).
Do not run a DDR write benchmark after loading weights. The block image
only reads DDR. Test the two tokens in order. Commands without -Program
use the currently loaded image.

    ./prepare0.ps1
    ./reference0.ps1
    ./simweights.ps1
    vlog -sv layer0.sv vec0.sv mac128.sv tb0.sv
    vsim -c work.tb0 -do "run -all; quit -f"
    ./blocktest.ps1
    ./float0.ps1

Reference0.cs reproduces fixed-point math for verification, using the
same ROM tables as RTL. Float0.cs independently reads the original BF16
tensors and performs double-precision arithmetic without INT4 or INT8.
Neither program participates in board inference.
## 實板結果，2026-12-17

使用 block.qpf 和 block.sof。若板上仍有完整權重且 ARM 已停在初始化中斷點，可執行下列指令。這會覆蓋暫時的 FPGA 映像並重跑五輪，無須重新上傳權重。

    ./blocktest.ps1 -Program
    ./float0.ps1 *> float0.csv

兩個固定位置依序為 Hello（9707）、空格加 world（1879）。運算從真實 embedding 開始。下表取 blockbench.log 十次硬體計時的平均值，時脈 100 MHz，未計 JTAG 指令與讀回時間。

| 項目 | 平均週期 | 毫秒 |
|---|---:|---:|
| 至 Q/K RoPE 完成 | 25567.4 | 0.255674 |
| 至注意力輸出投影和第一個殘差完成 | 46278.1 | 0.462781 |
| 整個第 0 層 | 310736.6 | 3.107366 |
| 其中七次矩陣乘法 | 267213.6 | 2.672136 |
| 矩陣乘法以外的時間 | 43523.0 | 0.435230 |

所有 10 個 realX_Y.bin 與對應 expectedX.bin 一致，每份 20224 個 32-bit 值，含 896 個最終輸出。相同輸入重複五輪，並非十個獨立 token。對照原始 BF16 權重、雙精度參考，最終輸出餘弦相似度分別為 0.97097521、0.97892151，RMSE 為 0.06221010、0.04273210。逐階段誤差見 float0.csv。

資源 3448 ALM，70 DSP，272 RAM blocks。慢速 85°C 時脈 setup 和 hold 裕量 +1.648 ns 和 +0.238 ns。Quartus 有未匹配的 Intel IP 約束和 JTAG TDI/TMS/TDO 未約束警告。

若 24 層都維持第 0 層的成本，另加前次矩陣測試推估的詞表投影時間，24 × 3.107366 + 68.067328 / 2.791285 ≈ 98.96 ms。這是樂觀預算。其他層係數切換、通用 KV 快取與長序列、最後正規化及 token 選擇未完整測量。此設計不能生成文字，沒有實測 10 tok/s。
