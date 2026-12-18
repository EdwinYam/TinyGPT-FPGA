# DE1-SoC DDR3 實板量測

2026-12-17，Cyclone V 5CSEMA5F31C6，Quartus Lite 20.1.1。無 MicroSD、無 Linux。透過 JTAG 載入 DE1-SoC SPL 至 OCRAM，ARM 完成初始化後停止，測試期間不搬運資料。Intel JTAG 和 FPGA-to-SDRAM 硬體介面連接 SystemVerilog 測試器。

每版先測 1 MiB，再測五次 256 MiB。下列統計只計五次大區塊。每輪先寫再讀，讀回時比對每個 256-bit 資料字。另以 JTAG DAP 抽查 36 個 32-bit 資料字。頻寬用十進位 GB/s，計算方式為位元組數乘時脈 Hz 再除以週期數和 10^9。寫入計至最後一拍被接受，讀取包含回傳延遲及讀寫切換。兩種方向分開量測，不可相加。

| FPGA 時脈 | 每批拍數 | 平均讀取 GB/s | 平均寫入 GB/s | 比對錯誤 |
|---|---:|---:|---:|---:|
| 100 MHz | 16 | 2.792316 | 2.47453 | 0 |
| 125 MHz | 64 | 2.791668 | 2.47453 | 0 |

最高讀取 2.79232 GB/s，與 2.8 GB/s 差 7.68 MB/s。125 MHz 未提升持續吞吐量。若每 token 讀 245 MB，單讀取約 87.74 ms，這不含量化參數、KV cache 或計算，未實測模型速度。

兩版 Quartus 時序摘要均無負 slack。生成的 SDC 有未匹配的 false path 警告，外部 I/O 仍有未約束路徑，結果僅代表此次實板測試。測試範圍為 0x10000000 至 0x1fffffff，非全容量測試。原始測試紀錄在 fabric.log、burst.log 及相應的 -cross.log。專案位於 ../../d3，重測方法見 README.md。
