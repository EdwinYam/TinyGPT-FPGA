## 實驗方法

同一顆 5CSEMA5F31C6、同一份 SOF，4 與 8 模式交替各五輪。每輪先初始化 FPGA 端 SDRAM 低 8 MiB，讀回 8192 個 1 KiB 區塊。控制器 100 MHz × 16 bit，每四字組成 64 bit 送往 512 × 64 dual-clock FIFO。消費端 50 MHz，兩個 4 KiB bank 輪替。填滿一個 bank 才能讀，4 lanes 用兩拍處理 64 bits，8 lanes 一拍。每個 signed INT8 權重只用一次，activation 為內部生成的 128 元素重複向量。運算為連續分路累加，32-bit wraparound。未計真實 GEMV 的逐列歸約與寫回、KV 或其他 DMA 競爭。

- 計時從 50 MHz 端收到讀階段訊號到最後 MAC 提交。測試資料寫入與 JTAG 不計。總拍數 = 首次發射前等待 + 有效發射 + 首次與末次發射間等待 + 2 拍管線排空。
- 有效 MB/s = 8,388,608 × 50 / 總拍數。利用率 = 有效發射拍數 / 總拍數，分母採當輪啟用的 lanes。穩態利用率排除啟動及排空。stall 是 MAC 等完整 bank 的拍數，不能直接歸因為 SDRAM 的單獨延遲。
- [離線核對程式](analyze.py) 確認模式、完成、無 overflow、逐字讀回、FIFO 輸出總量、發射拍數、各路累加以及時間分解。單一資料模式與最終累加值無法排除所有排列錯誤。初版 4-lane 高四路未停用，已排除。
- 本實驗只比較吞吐，不能由單一可切換設計推算兩版獨立面積或功耗。外部 SDRAM I/O 未完整約束，未做跨溫壓驗證。

## 重現

從 hardware-ablation 建立新的 build 子目錄並複製 mac-benchmark/bench.*，在該子目錄執行 quartus_sh --flow compile bench。檢查 STA 後，取得暫時載入與覆寫低 8 MiB 授權，再從 hardware-ablation 使用 Lab 4 Python 執行 python mac-benchmark/run.py 子目錄名稱。工具會恢復原始 Lab 4 SOF 並驗證 Once。僅核對紀錄可執行 python mac-benchmark/analyze.py evaluation/runs/實驗目錄。
