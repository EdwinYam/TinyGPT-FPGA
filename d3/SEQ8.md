# Qwen2.5-0.5B-Instruct 八位置因果解碼

## 實驗範圍

DE1-SoC，HPS 初始化 DDR3 後停止，PC 離線轉換權重和檢查結果。板上運算由 SystemVerilog 實作。一次只保留一條序列的 8 個位置，包括輸入。單一輸入 token 最多預測 8 個新 token，第八個輸出不再回送。沒有滑動視窗。每次新提示從位置 0 開始，只讀當前序列已更新的 KV。

self16/sweep16.ps1 以先前 awq_g128.scales 的自製通道係數和動態 INT16 比較量化選擇，保留 FP32 的其他運算。這批 88 例先前用於選型及驗證，現在重用作開發集。每項均計算與 BF16 的首選及前五一致數和平均 KL。

|投影權重配置|首選|前五|KL|
|---|---:|---:|---:|
|全部 W4|33|64|0.681|
|第 22 層 gate、up 為 W8|25|63|0.709|
|第 22 層所有有效投影為 W8|31|64|0.620|
|第 3、22 層 gate、up 為 W8|27|65|0.687|
|第 3、22 層所有有效投影為 W8|29|68|0.562|
|所有層 V、O 為 W8|39|68|0.608|

按首選一致數選擇 V、O 為 W8。位置 0 的注意力只有一項，此比較不反映 Q、K 的品質。上板保留全部 24 層 QKV，Q 和 K 各使用 V 的通道縮放以共用同一輸入向量。MLP、Q、K 和 tied LM Head 使用每 128 項一組的 INT4，V、O 的每組 INT8 分成低 4 位無號及高 4 位有號，高半的 scale 乘以 16。MAC 以相同 activation 消耗兩次。seq8.bin 為 275753472 bytes，另沿用 extra.bin 常駐的 Q16.16 embedding。初次上傳 115487 ms，檢查分段累積校驗值和 15 個抽樣位置。

## RTL 與軟體驗證

- seqdec.sv 控制投影、殘差、動態量化、RMSNorm、SiLU、LM Head、argmax 與回饋。context8.sv 對每層儲存兩個 KV heads，供 14 個 query heads 分組共用。Q、K 使用帶符號 18 位元、10 位小數，V 使用 12 位小數。RoPE 採前後半向量配對，theta 1000000。softmax 先減最大值再查指數及倒數表。位置 0 使用未縮窄的 V，同步存入 KV。
- self16/att_test.py 與 self16/tb.sv 在第 24 層寫入 8 個位置的隨機向量。ModelSim 的 6272 個注意力輸出逐項符合 NumPy。位置 0 僅寫 cache。
- GoldenSeq.cs 由打包後的位元組獨立重算各層及詞表分數。seqbench.tcl 分別檢查各位置和不經 PC 選詞的自動回饋。主機命令 bit 31 表示接續，bits 20:18 表示本次推論後的附加回饋次數，bits 17:0 為 token ID。狀態字 15 為最後位置，16 為整次命令週期，17 至 24 為各位置預測。自動回饋遇到 ID 151643 以上或位置 7 停止。
- self16/phrases.txt 是自行撰寫的 16 個英文短句。seqtoken.py 從官方 tokenizer.json 對簡單英文分詞，並驗證還原。每句重置歷史，以真實前文預測後續 token。93 個目標逐項加總負對數機率後取平均再取自然指數。沒有 BOS 或聊天模板。屬小型診斷集，不能外推至標準困惑度或一般聊天。
- bfseq.py 使用原始 BF16 權重及 FP32 運算，困惑度 36.75。GoldenSeq 定點參考 464.96，命中真實下一詞 10/93，與 BF16 首選相同 25/93。困惑度由軟體讀取完整 logits 計算。板上只回傳最終向量、最大值、token 及校驗碼。
- floatseq.py 的對照使用 FP32 累加、輸入及精確 softmax。packed 為使用實板封裝的權重與縮放，kv 模擬旋轉前 Q/K 和 V 的定點縮窄，bfkv 在 BF16 上做同一縮窄。其餘代號表示替換回 BF16 的區塊。packed 約 468.44，kv 467.23，bfkv 36.85，attention 429.53，head 452.38，mlp 40.99，gate 157.83，up 400.18，down 151.77。每次替換其他條件固定，影響不具加法性。這些結果指出 MLP 權重的影響較大，尤其是 gate 及 down。

## 重現

從 d3 目錄執行，各 PowerShell 腳本建議各用獨立 pwsh -File。沿用先前自製 AWQ 係數、額外 metadata、原始模型、BF16 logits 和板上 DDR3 embedding。Python 需要 NumPy。
1. self16/sweep16.ps1、packseq.ps1、python seqtoken.py、goldseq.ps1、python bfseq.py。若需做分項對照，使用 python floatseq.py packed 等。
2. python genseq.py 產生控制器、指令及 ROM。Quartus 編譯 seq8，輸出重導至 seq8.log。不要同時編譯其他 revision 的同名模組。
3. 確認 HPS 已停止且 quartus_stp -t checkextra.tcl 通過，執行 ./loadseq8.ps1 -Program、quartus_stp -t checkseq8.tcl。從 0x0e000000 起寫 DDR3，覆蓋前一版暫存權重。僅供專用實驗板使用。
4. ./seqtest.ps1 -Program 以 JTAG 載入暫存設計並執行。python seqmetrics.py 驗證輸出。prompt8.py 是簡單英文測試入口，板子就緒後可執行 python prompt8.py "Hello"。只接受英文字母、單空格與簡單標點，最多 8 個輸入 token。

## 實板驗收與速度版

兩個 revision 均為 110 MHz，TimeQuest 各角落無負 slack。seq8 初版累加後比較最大值未通過，增加一級暫存後重新模擬、編譯與實測。兩次 Quartus 編譯均有警告，127005 為 24 個有效 layer offsets 對應實體 32 深度 ROM 的尾端補零。地址僅使用 0 至 23。兩版各 189 筆均通過，包括 88 個位置 0、93 個給定真實前文的預測和 8 個逐步回送的預測。每筆核對 24 個逐層校驗碼、10752 bytes 最終向量、argmax、最大 logit 和詞表校驗碼。另以單次命令由 FPGA 自動回饋，每輪 8 個輸出，10 輪皆符合定點模型的 ID。

|項目|seq8 混合權重|fast8 全 INT4 投影|
|---|---:|---:|
|實板獨立輸入首選與 BF16 相同|33/88|27/88|
|短句困惑度，定點參考|464.96|531.96|
|短句預測與 BF16 首選一致|25/93|26/93|
|短句實際下一詞命中|10/93|11/93|
|ALM / DSP / RAM blocks|4681 / 77 / 369|4571 / 80 / 371|
|85°C setup slack|+0.788 ns|+0.961 ns|
|核心 tok/s|9.341|10.142|
|80 個輸出含 JTAG 毫秒|8587|7914|
|含 JTAG tok/s|9.316|10.109|

fast8 自動回饋最後位置約 100.49 ms，整輪平均達標。另以 diverse.tcl 變更 16 個起始 ID，共 128 個輸出、12675 ms、10.099 tok/s。checkdiverse.py 檢查每輪長度及首個預測，完整序列收於 fast/diverse.csv。量測包括 JTAG 命令和結果讀取，不含初次 DDR 載入、編程、啟動工具及主機分詞。每輪重設上下文，非單一長序列。

以 Hello 起始，seq8 生成兩次換行後接 I have a lot of things to，fast8 則接 # 4.1.1。品質仍不足以用作一般聊天。另測 seq8 輸入 The capital of France is 時輸出 a country, (，內容不正確。

fast8 採 12 位尾數加 4 位移量重建 Q24 scale，每 16 組以 33 個 DDR beats 傳送，矩陣尾端補齊 16-beat bursts。位置 0 省略 Q，保留 K/V。額外乘法管線合併 SiLU 乘 up 後的通道縮放。fast8.bin 為 256361984 bytes，載入 107020 ms。使用 genfast.py、packfast.ps1、goldfast.ps1、fast8.qpf、loadfast8.ps1 -Program、checkfast8.tcl、fasttest.ps1 -Program 和 fastmetrics.py。與 seq8 共用 DDR 位址，切換必須載入對應權重及 SOF。此次最後保留 fast8。兩版可用 prompt8.py 操作。請勿將 bitstream 與不同版的權重混用。
