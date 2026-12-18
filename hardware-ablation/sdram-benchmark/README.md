# DE1-SoC FPGA SDRAM 實測與 V2 決策 · 2026-12-15

[五輪 CSV](bandwidth.csv) · [原始 JTAG](../evaluation/runs/sdram-20261215-085533/measure.log) · [恢復](../evaluation/runs/sdram-20261215-085533/verify.log) · [RTL](bench.sv)

FPGA 端 x16，PLL 100 MHz，外送時鐘相移 +6 ns，CL3，BL1 連續發命令。固定 8192 個 bank/row 組合，每塊從 column 0 開始。完整測試區為低 8 MiB，短讀為每列前綴。各階段從第一次 ACT 到最後一次刷新等待結束，排除初始化、JTAG、主機。每區塊有 22 拍額外成本，含 precharge、refresh，短讀刻意每塊都關列。板上計數器拍數與排程逐項相符。MB/s = payload bytes × 100 / cycles。

| 操作 | 每輪有效資料 | 每輪拍數 | 五輪中位 MB/s | 最大減最小 |
|---|---:|---:|---:|---:|
| 1024 B 寫 | 8 MiB | 4374528 | 191.760 | 0 |
| 1024 B 讀 | 8 MiB | 4374528 | 191.760 | 0 |
| 128 B 讀 | 1 MiB | 704512 | 148.837 | 0 |
| 32 B 讀 | 256 KiB | 311296 | 84.211 | 0 |
| 同列 128 B 寫再 128 B 讀 | 合計 2 MiB | 1409024 | 148.837 | 0 |

每輪比對 5,373,952 個 x16 資料，共 26,869,760 字零錯誤。固定地址衍生 pattern，混合階段重寫相同值，不能單獨證明每次改寫成功。五次為一次配置後的相同排程，未掃溫壓、全容量或隨機存取。兩次舊版讀回錯誤，已排除。最終版上升緣取樣、五拍比對。467 ALM、1 M10K、0 DSP。慢速 85°C 內部 setup/hold +4.061/+0.359 ns。外部 I/O 未作完整時序約束，正式整合需補約束和壓力測試。最後回復 Lab 4 Once 191667 拍。

## V2 第一版

- SDRAM 100 MHz，非同步 FIFO 接 50 MHz 核心。權重 1 KiB 對齊，兩個 4 KiB ping-pong buffers。GQA KV8 每層每位置 128 B，先試連續 8 位置組成 1 KiB tile，分開測實際 K/V 讀序。
- 線性層 W8 每核心拍最多供應 3.835 個新權重。先做 4 個權重 lane × 4 個 token，共 16 INT8 MAC。單 token 啟用 4 個，四路共享權重時需要 15.34 MAC/拍。W4 後續評估 8×4。若驗證 K+1 個位置，四路先測 K=3。Attention 的 QK/AV 平行度需獨立量測。
- 12 層 T=1024 W8/KV8 假設每 token 權重 2,346,112 B 以 1 KiB 串流，KV 1,572,864 B 按 128 B 讀，純搬移約 22.8 ms，約 43.9 token/s 上限。未計算力、控制、寫回和額外流量。
- 下一步將 DMA、FIFO、雙緩衝與 MAC 串接，在 backpressure 下測有效吞吐和停頓拍數，再做 4/8 lanes A/B。此處未驗證 V2 整機、FlashAttention 或 speculative 加速比。

## 重跑

在 hardware-ablation 新建 build 下的獨立資料夾，複製 bench.qpf、bench.qsf、bench.sv、bench.sdc 後於該處執行 quartus_sh --flow compile bench。檢查時序。取得當次燒錄授權後從 hardware-ablation 用 Lab 4 Python 執行 python sdram-benchmark/run.py 資料夾名稱，會覆寫 FPGA SDRAM 低 8 MiB 並恢復 Lab 4。以 python sdram-benchmark/analyze.py evaluation/runs/實驗目錄 離線核對。
