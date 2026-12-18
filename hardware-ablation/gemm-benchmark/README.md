# DE1-SoC INT8 GEMV / GEMM 實板結果

2026-12-15。V2 多位置線性層採用 4 條權重 lane 廣播給 4 個 token，單位置保留 4×1 路徑。三份獨立 SOF，每份依序跑五組輸入，每組三種 shape。計時為 MAC 核心 50 MHz，自接收讀取階段訊號至最後寫入片上 output RAM。每次從空 bank 開始。排除 JTAG、合成權重預寫 SDRAM、主機載入 activation，以及讀回驗證。無跨層預取。

[RTL](template.sv) · [九組中位數](summary.csv) · [完整 45 筆](trials.csv) · [資源](resources.csv) · [Python 參考與驗證](analyze.py)

| W (M×K) | 4×1 MMAC/s | 4×2 | 4×4 | 權重 MB/s | 整體利用率 | 扣啟動與排空 | 總拍 | 有效 | 中途等待 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128×128 | 154.71 | 309.42 | 618.85 | 154.71 | 77.36% | 96.88% | 5295 | 4096 | 132 |
| 352×128 | 176.40 | 352.80 | 705.60 | 176.40 | 88.20% | 96.24% | 12771 | 11264 | 440 |
| 128×352 | 176.40 | 352.80 | 705.60 | 176.40 | 88.20% | 96.24% | 12771 | 11264 | 440 |

每組五輪週期極差零。三版均首次等待 1061 拍、排空 6 拍。總拍 = 1061 + MK/4 + 44 × (MK/4096 − 1) + 6。各項與板上計數一致。有效 MB/s = MK × 50 / 總拍，MMAC/s = MB/s × N，利用率 = 有效拍 / 總拍。4×4 同時完成四個位置，單次呼叫延遲不變。優先實驗跨矩陣預取或更小首塊，觀察首塊等待與 block 切換的取捨。

| SOF | ALM | DSP | M10K | 暫存器 | 最差 setup / hold ns | 證據 |
|---|---:|---:|---:|---:|---:|---|
| 4×1 | 844 | 4 | 15 | 1778 | +3.758 / +0.118 | [實驗目錄](../evaluation/runs/gemm-20261215-095002) |
| 4×2 | 999 | 8 | 18 | 2219 | +3.650 / +0.117 | [實驗目錄](../evaluation/runs/gemm-20261215-095026) |
| 4×4 | 1300 | 16 | 23 | 2969 | +3.748 / +0.113 | [實驗目錄](../evaluation/runs/gemm-20261215-095049) |

## 數值與介面

Y = clip_INT8(round(W X / 1024))，W 為 M×K，X 為 K×N，N 是 1、2 或 4。signed INT8 × INT8、INT32 分路累加、兩級加法樹、最近整數捨入，正負半值遠離零。每列獨立，K=352 時跨 bank 保留部分和。每 8 列打包寫一次 M10K，低位元組先排較早的列，同列依 token 排列。activation 和 output 已由 Fitter 確認為雙埠記憶體。JTAG 144-bit source 與 504-bit probe 的讀寫範例見 [read.tcl](read.tcl)。僅支援列出的三種尺寸，權重採可重現的 SDRAM 地址圖樣，非訓練完成的 checkpoint。非一般用途 BLAS 或完整 Transformer。

21,280 個輸出全部逐 byte 相符，含 3,290 個飽和、12 個半值案例。合成資料和固定縮放只驗證運算，正式模型要重新校準 scale。SDRAM 逐字核對無錯、無 FIFO overflow。資源含 JTAG 與測試控制。外部 SDRAM I/O 未完整約束，未作全溫壓簽核。每次已恢復 Lab 4 並驗證 Once 191667 拍。

## 重現

在 hardware-ablation 用 Lab 4 Python 跑 python gemm-benchmark/generate.py 4 新目錄名，於 build 的該目錄執行 quartus_sh --flow compile bench。4 可換 1 或 2。核對時序，取得當次暫時燒錄與覆寫低 44 KiB FPGA SDRAM 授權後回 hardware-ablation 跑 python gemm-benchmark/run.py 新目錄名 4。三版離線重算使用 python gemm-benchmark/summary.py evaluation/runs/gemm-20261215-095002 evaluation/runs/gemm-20261215-095026 evaluation/runs/gemm-20261215-095049。
