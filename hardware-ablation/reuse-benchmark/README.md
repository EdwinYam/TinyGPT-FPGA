# V2 INT8 多 token 權重重用 · DE1-SoC · 2026-12-15

採用 4 條權重 lane。多位置 prefill 與 speculative verification 以 4×4 作下一版原型，單位置 decode 保留 4×1 模式。尚未測試動態切換或完整模型。

| 組態 | MMAC/s | 相對吞吐 | ALM | DSP | M10K | Registers | 最差 setup/hold ns | 原始紀錄 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 4×1 | 191.671 | 1× | 638 | 4 | 12 | 1288 | +3.682/+0.121 | [JTAG](../evaluation/runs/reuse-20261215-092922/measure.log) |
| 4×2 | 383.342 | 2× | 731 | 8 | 12 | 1444 | +3.072/+0.116 | [JTAG](../evaluation/runs/reuse-20261215-092944/measure.log) |
| 4×4 | 766.684 | 4× | 958 | 16 | 12 | 1753 | +3.378/+0.120 | [JTAG](../evaluation/runs/reuse-20261215-093005/measure.log) |

[彙總](summary.csv) · [4×1](4x1.csv) · [4×2](4x2.csv) · [4×4](4x4.csv) · [最終恢復](../evaluation/runs/reuse-20261215-093005/verify.log)

三份獨立 Quartus 20.1 編譯，依序每版五輪。每輪 8 MiB 權重，SDRAM 100 MHz、512×64 FIFO、雙 4 KiB bank、50 MHz MAC。每拍四個 signed INT8 權重同時供給 N 個不同的 128 元素固定 activation 向量，各自四路 32-bit 模累加。每版五輪中位數相同，週期極差零。每次重新配置後恢復 Lab 4 並核對 Once 191667 拍。

計時從核心收到讀取階段訊號至最後累加提交。啟動 1061、有效 2097152、等待 90068、排空 2，合計 2188283 拍。MAC 利用率 95.8355%，扣啟動與排空 95.8821%。每輪時間 43.76566 ms。權重 MB/s = 8388608 × 50 / 總拍，MMAC/s = 權重 MB/s × N。每個 DSP 約 47.92 MMAC/s。吞吐隨 DSP 線性成長，單輪延遲相同。15 輪逐字檢查通過、無 FIFO overflow、35 組 token 的 140 個分路累加值均與 Python 相符。

限制包括合成權重與固定 activation ROM，未計初始化、動態 activation 供應、逐列歸約、寫回、KV 競爭、draft 及接受率。面積含控制器與 JTAG。SDRAM 外部 I/O 未完整約束，未驗證全溫壓。此處量測 MAC 吞吐，不可直接換算生成加速比。

## 重現

在 hardware-ablation 以 Lab 4 Python 執行 python reuse-benchmark/generate.py 4 新目錄名，第一參數可用 1、2、4。於 build 中對應新目錄執行 quartus_sh --flow compile bench。檢查時序並取得當次上板授權後，回 hardware-ablation 執行 python reuse-benchmark/run.py 新目錄名 4。會改寫 FPGA SDRAM 低 8 MiB 並恢復 Lab 4。離線重算可用 python reuse-benchmark/summary.py 加上三個 evaluation/runs 實驗目錄，依 1、2、4 順序傳入。
