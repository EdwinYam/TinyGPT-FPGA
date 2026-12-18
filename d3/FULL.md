# DE1-SoC single-token Qwen2.5-0.5B-Instruct decoder

The hardware accepts a vocabulary ID at position 0 with empty history. Each
command starts a fresh context. This is a first-token benchmark. Feeding a
previous output back alone loses the prefix.

* full.sv contains the PLL, JTAG control and DDR port. decoder24.sv steps
  through prog24.hex and uses map24.hex to translate numeric layer order
  to the physical tensor ordering. Only table entries 0..23 are selected.
* A command reads the selected embedding and 24 layers of INT4 projections.
  At position zero RoPE is the identity and softmax of a single score is
  exactly one. The engine still runs Q/K/V, then broadcasts each V head to
  its seven query heads. It executes O, residual, post-attention norm,
  gate/up, SwiGLU, down and the final residual, feeding the next layer.
* vec0.sv implements normalization, dynamic INT8 scaling and fixed-point
  math. mac128.sv computes signed INT4 x INT8 products. Dequantization
  overlaps the next dot product. Final RMSNorm and dynamic quantization
  precede 38 groups of tied-output rows. The last group has 384 rows.
  Argmax compares signed Q16.16 logits after per-row dequantization. Ties
  keep the lowest ID. Greedy raw logits, no sampling or chat template.
* The PC transfers weights, requests inference, decodes the returned ID
  and checks results. ARM remains halted after DDR3 initialization.
  The software references run independently and are not inputs to RTL.

## Data and rebuild

Use PowerShell 7 from d3 with a dedicated board. Never run with a live OS.
Initialize HPS as described in ../qwen_fpga/ddr_probe/README.md. Use Q128.md
to pack and load the original qwen.bin image at 0x10000000. The loader
below adds extra.bin at 0x1f000000 through 0x3fb4ffff and preserves qwen.bin.
This area contains 24 coefficient pages, final gamma, all LM scales, and
at offset 4 MiB a separate Q16.16 copy of all BF16 input embeddings.
The DDR readback test overwriting the model area must not be run here.

    Add-Type -Path "$PWD/Build24.cs"
    [Build24]::Run("$PWD")
    ./load24.ps1 -Program
    ./gen24.ps1
    quartus_sh --flow compile full
    ./golden24.ps1
    ./fulltest.ps1 -Program

With a programmed board and both DDR images resident, ./fulltest.ps1
repeats the benchmark without programming. Runtime registers are word
addressed in the following order at byte offsets 0,4,...: design magic
(write input ID to start), state, cycles, end-of-layer-stack, start of LM
head, matrix cycles, PC, layer, logits counted, winning ID, winning logit,
logit checksum, parameter load cycles, input ID and final activation step.
At 0x100 there are 24 rotating XOR checksums of layer outputs. These are
diagnostics rather than collision-resistant proofs. At 0x20000 read the
last residual, normalized vector and quantized vector (896 int32 each).

## 實板結果，2026-12-17

目前板上為 full.sof。若電源與 DDR 內容保持不變，可在 d3 執行以下指令。輸入為官方 tokenizer 的單一 ID。每次執行獨立預測，不帶入上一次的歷史。

    ./first.ps1 -Id 9707

首筆硬體預測 Hello (9707) → 承 (99480)。genbench.log 內的 9 筆計時平均為 9,412,952.33 個 100 MHz 週期，即 94.12952 ms。24 層含輸入載入平均 69.47521 ms，Final RMSNorm 和量化 0.03102 ms，LM Head 與 Argmax 24.62329 ms。快取為空，結果不代表多 token 解碼。

| 輸入 | 實板與固定點參考 | 原始 BF16 權重的雙精度參考 |
|---|---|---|
| Hello (9707) | 承 (99480) | 兩個換行 (271) |
| The (785) | 承 (99480) | " following" (2701) |
| Hi (13048) | 扬 (99770) | 兩個換行 (271) |
| What (3838) | 承 (99480) | " percentage" (11414) |
| Once (12522) | 承 (99480) | " you" (498) |

五個輸入皆通過每層校驗值、最終殘差向量、正規化向量、INT8 輸入、全詞表分數校驗值、Argmax ID 與最大分數比對。校驗值不是逐元素的完整 logits 比對。原始浮點參考首選吻合 0/5，量化品質有嚴重問題，不能用硬體與量化參考一致來推定語言品質。

第一次分開讀狀態和 ID 的主機測試為 25/2.503 s。合併讀取後，sustained.tcl 連續 100 次命令共 9.800 s，平均 10.204 次/秒。包含 JTAG 命令與 ID 讀回時間，不含初始化、啟動 System Console 與文字轉換。五個輸入各重複 20 次。若要重跑，請在 Quartus 工具路徑下使用 system-console --script=sustained.tcl。

實驗檔案包括 genbench.log、sustained.log、gold24_*.txt、hw24_*.txt、fp24.log。FP24.cs 以 BF16 原始權重和 double 計算，fp24.log 欄位依次為輸入、浮點首選、浮點最高分、量化首選、其浮點分數與其浮點排名。Golden24.cs 為整數參考，兩者都沒有控制 FPGA 的 token 選擇。

Quartus 配置 3,227 ALM、70 DSP、266 RAM blocks。100 MHz Slow 85°C setup/hold slack 為 +1.751/+0.172 ns。層地址 ROM 只初始化有效的 24 筆，Quartus 對其餘 8 筆補零並報告 127005 警告，RTL 僅訪問 0..23。保留 Intel IP 約束和外部 JTAG 腳位的時序警告。DDR 資料與 FPGA 映像均為揮發性。
