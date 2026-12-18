# fast8 的 MLP 權重校準

模型為 Qwen2.5-0.5B-Instruct。僅改變 24 層 gate、up、down 的 INT4 權重、群組 scale 及對應的反向通道係數。沿用 fast8.sof 的純 SystemVerilog 推論、動態 INT16、8 個上下文位置、原有 embedding、注意力和 LM Head。PC 預先做校準和驗證，板上使用原本的乘法器、縮放和反量化管線，無需修改 RTL。模型映像大小仍為 256361984 bytes。

## 資料和方法

使用自行撰寫的英文短句。rescue/cal.txt 的 48 句用於提取 BF16 多位置輸入，rescue/val.txt 的 12 句共 67 個預測位置用於選型。此前的 self16/phrases.txt 16 句共 93 個預測位置只用於本輪最終評估。它是沿用舊實驗的小型診斷集。每句重設歷史，以真實前文預測下一詞。沒有聊天模板，PPL 為 exp(mean NLL)。

每通道依 RMS 與中位數的比值取 0.42 次方，限制在 0.1 至 16，反向比例先轉為 Q16.16。離群值版本對每列每 128 個權重，以校準二階矩加權誤差，在峰值、兩個裁剪比例與高能量通道對齊候選中選 scale。GPTQ 版本使用每組獨立的阻尼 Hessian、依 activation 能量排序、逆矩陣 Cholesky 分解和逐欄誤差回饋，沒有跨組傳遞。部署時轉回原欄序。縮放仍為 12 位尾數與 4 位移量。

|定點軟體候選|驗證 PPL|
|---|---:|
|原 fast8|570.29|
|多 token 校準|61.90|
|校準與離群值處理|64.19|
|校準與分組 GPTQ|65.80|
|全部合併 outgptq|58.23|
|BF16 權重 FP32 運算|50.64|

最終測試的原 fast8、outgptq、BF16 困惑度分別為 531.96、48.99、36.75。與 BF16 的首選一致數從 26/93 升至 64/93。困惑度由離線定點模型的完整 logits 計算，板上讀回分層校驗碼、最終向量、最大值、首選 ID 和全詞表校驗碼。

## 重現

從 d3 執行。rescue_data.py 產生 token，rescue_cal.py 收集多位置校準資料，rescue_pack.py cal out gptq outgptq 將各映像放入 D:/Qwen535/mlp。rescue_ref.ps1 帶模式名逐一評估，rescue_bfval.py 為 BF16 對照。選型後執行 rescue_deploy.py outgptq 產生上板腳本和校驗值，rescue_ref.ps1 outgptq -Test 產生最終定點參考。需使用原專案的 Python 及 NumPy、PowerShell 7、Quartus 20.1。

重新上板時先確認專用板 HPS 初始化及停止，checkextra.tcl 通過。執行 ./loadrescue.ps1 -Program，再執行 ./rescue_verify.ps1。此動作覆蓋先前的 DDR3 權重。勿用舊 loadfast8.ps1 載入原始映像。選定權重在 D:/Qwen535/mlp/outgptq.bin，SHA-256 記於 rescue/winner.txt。板上測試後可用 prompt8.py 執行短英文提示。

## DE1-SoC 結果

DDR3 載入 106550 ms，18 個位置抽查通過。189/189 筆符合定點參考，包括 88 個單 token、93 個短句位置、8 個回饋位置。單 token 與 BF16 的一致數由 27/88 提高為 47/88。以 Hello 為起點，FPGA 連續生成兩次換行及 I have a question on the topic。10 輪共 80 個輸出 7931 ms。另用 16 個不同起始 ID，128 個輸出含 JTAG 約 10.05 tok/s，核心 10.14 tok/s。每輪 8 個位置，排除一次性上傳及工具啟動。測試 The capital of France is 的輸出為 a very famous tourist，未正確回答。仍不適合一般問答。
