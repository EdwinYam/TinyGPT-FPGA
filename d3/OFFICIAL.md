# Qwen2.5-0.5B-Instruct 官方量化比較與 DE1-SoC

## 模型和評估範圍

Hugging Face 的兩個檔案都下載到 D:/Qwen535，與各自 API 回傳的 LFS SHA-256 相符。版本鎖定在本次實測的 revision。

|模型|本機檔案|SHA-256|
|---|---|---|
|[GPTQ-Int4](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GPTQ-Int4/tree/c34a4a91629f09f73a285f32dbd26106b033c654)|GPTQ-Int4.safetensors|44a35e86a46fe9735e3d8bc85a3c015a6d5d51dbf9917f907b18593dbe8bac3a|
|[AWQ](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-AWQ/tree/db09cd27ead7fee40cdee309693cf83601b9c899)|AWQ.safetensors|c50d807b7bed7ff314308972e0f4bcf4e5a70bc60ad88fc7df53940831ed0c1b|

沿用 Sweep.cs 的 24 個輸入與 holdout.ps1 的 64 個輸入。每次僅有位置 0，沒有歷史 KV。此時注意力的權重恆為 1，直接複製 V 到每組的 7 個 query heads。24 層、Final RMSNorm、全詞表及 argmax 均有執行。沒有測聊天、長文本困惑度或連續解碼。Top-1 是對原 BF16 權重、FP32 計算之首選的重現率。Top-5 使用嚴格大於參考 token 分數的項數加一，並列採最佳名次。KL 方向為 BF16 到待測分布，單位 nat。

軟體 A16 對每個 block 中的 V、O、gate、up、down 投影輸入取 FP16 捨入，A8 則按向量最大絕對值動態量化到 ±127。其他運算和矩陣累加使用 FP32。原始 LM Head 預設保留 F16 權重和 FP32 輸入，H4 才連同最後輸入一併量化。這是控制變因的模擬，與 GPU 推論框架不保證逐位一致。

GPTQ 先驗證 g_idx，再沿輸入維度解包，zero 取存值加一。AWQ GEMM 沿輸出維度解包，權重和 zero 使用相同的 [逆排列](https://github.com/casper-hansen/AutoAWQ/blob/main/awq/utils/packing_utils.py)。crosscheck.py 以獨立 NumPy 版本重算 5 個 ID，兩模型各 5 個首選均與 C# 一致。兩個 checkpoint 的 embedding 與 BF16 最大絕對差 2.98e-8。AWQ 的 lm_head.weight 與 embedding 完全相同。

## 精度和定位

見 official/results.csv，分列兩批及合計。官方版本以 AWQ A16 最佳，首選 22/88，前五 43/88，KL 1.527。先前自行校準的 AWQ 定點版在同一批輸入首選 24/88，前五 54/88，所以官方模型沒有改善這個基準。原始 BF16 與投影輸入 A16 的對照為 88/88。只把 BF16 投影輸入壓成 A8 則降至 6/88。GPTQ 即使用 A32 也只有 2/88，顯示保留 activation 精度不足以消除其 checkpoint 與原模型間的差異。

第 22 層指從 1 開始計數的 model.layers.21。official/trace.csv 比較整批殘差向量，AWQ A8 的 cosine 在第 21 到 22 層從 0.999 降到 0.631。只量化第 22 層 gate 輸入為 A8，其他層維持 AWQ A16，僅命中 1/88。只改 up 為 2/88，只改 down 仍有 19/88。gate 與 up 輸入平均峰值為 RMS 的 29.89 倍，模擬 A8 後 96.95% 的值為零。down 的零值比例更高卻沒有同等影響，因此只看稀疏度不足以判定敏感度。僅保留第 22 層為 A16 也不能修復其他層累積的誤差。以上測試均無重新訓練。

## 硬體設計與重現

off16 將官方 AWQ 的 24 層 V、O、gate、up、down 原始 4-bit 碼重新排列，保留非對稱 zero。每組將 5-bit zero 與 27-bit scale（24 位小數）放入一個 32-bit 字。omac.sv 的 128 lanes 先減 zero 再乘動態 INT16。ovec.sv 以峰值映射至約 ±32512，保留舊版反量化步距並在 MAC 多右移 8 位。使用 Q16.16 殘差和向量，沒有 IEEE FP16 運算器。原始 FP16 LM Head 有 272269312 bytes，為達頻寬需求另採每 128 項非對稱 min/max INT4。板上沿用既有 Q16.16 embedding。off16.bin 為 252357120 bytes，不含獨立常駐的 embedding。一次上傳 107490 ms，15 個 DDR3 抽樣均通過。

工作目錄為 d3。以獨立 pwsh -File 執行各腳本，避免 Add-Type 類別衝突。需要原有模型、bf.logits、holdout/bf.logits、兩批輸入清單、sigmoid.hex 和已初始化的板子。
1. download-official.ps1 抓取模型，compare.ps1 分別帶 BF16、GPTQ-Int4、AWQ。crosscheck.py 使用 NumPy。traceofficial.ps1、ablate.ps1、projstudy.ps1、outlier.ps1 產生診斷資料。
2. packofficial.ps1、goldofficial.ps1、official_metrics.py 依序建立 DDR 映像、定點參考和分數表。
3. genofficial.py 從先前版本生成 SystemVerilog 和指令 ROM，再執行 quartus_sh --flow compile off16，將完整輸出寫入 off16.log。請等編譯和時序分析全部完成。
4. 確認 HPS 停止且 checkextra.tcl 通過，再用 loadoff16.ps1 -Program 寫 DDR3，off16test.ps1 -Program 載入 SRAM 並做 88 筆比對，official_board.py 彙整，offwall.ps1 以 5 個 ID 重複 20 輪。權重自 0x0f000000 起，會覆蓋舊版暫存映像。切回原 AWQ 需重傳 awq.bin。請勿在有作業系統運作的板子上直接寫入。

## 2026-12-17 實板驗收

第一版漏了在 op 12 重新計算峰值前清零。checkpeak.ps1 重現該錯誤後可匹配最初 88 筆結果。已在 odec.sv 和 genofficial.py 修正，重新編譯與下載 SRAM，以下數字只用修正後版本。official/before.log、off16_before.sof 和 debug_ 檔案僅用於追查舊問題。

- 100 MHz，慢速 85°C setup slack +1.958 ns。4225/32070 ALM，73/87 DSP，293/397 RAM blocks。Quartus 0 errors、406 warnings。127005 對應 layer address ROM 的 24 個有效項目在實體 32 深度中補零，層索引限制為 0 至 23。
- official/hardware.csv 記錄 88 筆。每筆比對 24 層的校驗碼、最後 10752 bytes 的向量、首選 ID、最大 logit 和全詞表 32 位校驗碼，88/88 與原定點參考相符。校驗碼不等於逐項讀出所有 logits，排名和 KL 取自對應定點參考。
- FPGA 與 BF16 首選一致 22/88，前五 40/88，平均 KL 1.6181。與官方 AWQ A16 首選相同 61/88。Hello (9707) 在 BF16 為 271、AWQ A16 與實板均為 11。
- 核心平均 95.2191 ms，範圍 95.2154 到 95.2235 ms，約 10.502 次/秒。24 層結束在 69.2686 ms，head 從 69.2997 ms 起算約 25.9195 ms。矩陣階段總共 89.8661 ms，已包含在上述時間。
- off16wall.log 記錄 100 次含 JTAG 的獨立請求，共 9905 ms，10.096 次/秒。不含第一次載入權重和啟動 System Console。這個測量沒有 KV cache 或自回歸 token 回饋，不能外推連續生成吞吐量。
