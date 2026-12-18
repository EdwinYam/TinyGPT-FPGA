# Qwen2.5-0.5B-Instruct AWQ 實板實驗

只測單一輸入 token 在位置 0 的下一個 token。24 層均使用真實模型權重。沒有過去的 KV，因果注意力只有一項，softmax 恆為 1，故直接複製 V 到對應的 7 個 query heads。這項簡化不可沿用於位置 1 之後。

## 比較方式

Sweep.cs 以原始 BF16 權重做 FP32 運算，包含未量化的 embedding 和 tied LM head。量化路徑保留輸入 embedding、norm 和 bias，對線性層及 LM head 使用對稱 W4，activation 逐向量動態 A8。mix 把 V、O 改用 W8。g128 每 128 個連續權重共用一個 scale，row 每一輸出行共用一個。AWQ 依據 [原始論文](https://arxiv.org/abs/2306.00978) 的通道縮放概念自行實作。用 32 個獨立校準 ID 的平均絕對 activation，逐矩陣搜尋 7 個指數，在 64 個取樣輸出上最小化均方誤差。未加入裁剪搜尋。並非官方 AWQ checkpoint。

summary.csv 使用 24 個指定 ID 選方案。holdout/summary.csv 另用 64 個從詞表抽出的 ID，排除與校準和選型重複者。此抽樣與自然文章的頻率分布不同。Top-5 計算 BF16 首選分數在量化版的排名，並列採最佳排名。KL 為全詞表 BF16 到量化模型的平均 KL 散度，單位為 nat。fixed_summary.csv 使用定點模擬的完整 logits。硬體只回傳 argmax、最大值和校驗碼，無法直接估算整個分布。

## 重現

從 d3 目錄分別以 pwsh -File 執行 sweep.ps1、pack.ps1、agold.ps1、fixedscore.ps1、holdout.ps1、gold64.ps1、score64.ps1。後兩者需同一份校準係數。使用 Python 3 執行 genawq.py 可重建 RTL 和指令 ROM，再以 quartus_sh --flow compile awq 編譯。awq.qsf 與 full.qsf 是不同的 revision，使用不同的同名模組，請分開編譯。

確認 DE1-SoC 的 DDR3 已初始化、ARM 停止且 extra.bin 已於 0x1f000000 駐留。依序執行 quartus_stp -t checkextra.tcl、./loadawq.ps1 -Program、quartus_stp -t checkawq.tcl、./awqtest.ps1 -Program、./test64.ps1 和 ./wall.ps1。只重新配置 FPGA SRAM。awq.bin 從 0x0f000000 起覆蓋舊版 DDR 權重，切回 full 前要重傳原來的 qwen.bin。不要在執行作業系統的板子上直接寫入這些位址。

## 資料流

25 頁各 64 KiB 的係數之後為 24 層 V、O、gate、up、down 以及詞表矩陣。每 17 個 256-bit DDR beats 中，第一個含 8 個 Q8.24 權重 scale，之後每兩拍含一組 128 個 INT4。amac.sv 將各組 dot 乘 scale 後累加。avec.sv 的 op 13 乘 Q16.16 反向通道係數，gate 和 up 各自動態量化。adec.sv 控制所有層及 151936 項 argmax。PC 負責離線轉檔、參考和測試控制。wall.ps1 測 100 次獨立請求，包含 JTAG 指令和狀態讀回，不含首次權重上傳。

## 2026-12-17 實測

|軟體方案|指定 24 首選 / 前五|平均 KL|另抽 64 首選 / 前五|平均 KL|
|---|---:|---:|---:|---:|
|row|0 / 0|8.504|0 / 2|7.248|
|g128|0 / 0|6.315|0 / 2|8.012|
|mix|0 / 0|9.093|0 / 0|6.969|
|mix_g128|0 / 0|6.511|0 / 2|6.554|
|awq_g128|18 / 22|0.619|12 / 33|1.060|
|mix_awq_g128|16 / 22|0.675|15 / 36|0.970|
|awq_fixed|13 / 21|0.902|11 / 33|1.171|

上板為依第一批選出的 awq_g128 定點版。另一批軟體比較以 mix_awq_g128 較佳，不能據此宣稱純 INT4 對所有輸入最接近 BF16。88 筆逐層 32 位校驗碼、最終 10752 bytes、最大值、argmax 和全詞表校驗碼均與 GoldenAwq.cs 相符。詳見 board_awq.csv、awqbench.log、bench64.log。完整 logits 只在離線參考端儲存。

100 MHz 核心平均 97.31 ms，24 層 71.35 ms，LM head 25.92 ms，全部矩陣讀取與運算共 89.87 ms。100 次獨立 JTAG 請求採原版 after 80 為 10083 ms，after 78 為 10065 ms，after 94 為 10940 ms，等待到第 97 ms 再輪詢為 10188 ms。每次均檢查回傳 ID。沒有達成含 JTAG 的 10 次/秒。初次載入 104326 ms。

Quartus 使用 3508 ALM、267 RAM blocks、73 DSP。第一次燒錄時空的時序摘要通過了腳本，已改成拒絕空檔。最終 awq.sta.summary 無負 slack，慢速 85°C 核心 setup slack +2.112 ns。Quartus 127005 警告為 24 個 layer offsets 對應實體深度 32，未使用的 8 個位置補零。只讀取索引 0 到 23。
