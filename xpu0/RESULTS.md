# XPU-0 實板驗證

2026-12-18，DE1-SoC Cyclone V 5CSEMA5F31C6，50 MHz。使用單一 xpu0.sof，依序載入 11 個指令程式。C++ 產生預期值，ModelSim 與實板經由相同的匯流排測試資料逐字核對。另用 Python 直接驗算訓練數學。

## 排程實驗

矩陣工作為 [16,32] × [32,16]，向量工作為 1,024 個元素乘法，再將前 256 個元素和矩陣輸出相加。兩版只改動 MUL 是否等待 GEMM 事件，最後的 ADD 一律等兩者完成。兩版各讀回 1,536 個輸出，逐字相同。

| 指標 | 串行 | 重疊 |
|---|---:|---:|
| 核心週期 | 9,486 | 8,458 |
| 核心時間 | 189.72 µs | 169.16 µs |
| 同拍發出矩陣和向量操作 | 0 | 1,024 |
| 同時 busy 的週期 | 0 | 1,027 |
| 矩陣 MAC | 8,192 | 8,192 |
| 向量元素 | 1,280 | 1,280 |

在這個微基準上節省 1,028 拍，時間縮短 10.84%，加速 1.122×。計時從硬體接受啟動後到 drain 完成，包含 fetch、等待及管線排空，排除程式與資料傳輸。這是一次確定性週期量測，無法外推到任意模型或主機端吞吐量。

## 訓練與推論

四筆樣本、三個輸入、兩個輸出，無 bias。訓練程式依序執行 Z=XW、ReLU、輸出誤差、ReLU 反傳、dW=XᵀdZ、dX=dZWᵀ、梯度乘 1/8、權重更新及第二次前向運算。共 10 條計算指令，96 個 MAC、44 個向量元素，172 拍即 3.44 µs。獨立 Python 程式驗算 56 個實板值，包括中間值、梯度與新權重。

半平方誤差總和由 0.58984375 降至 0.30559540。Loss 由主機根據讀回結果計算。權重更新和第二次前向均在 FPGA 上完成。梯度圖由 C++ 手動發出，採用 Linear 及 ReLU 的實值導數並以 Q8.8 運算。這個例子驗證一個更新步驟，未證明一般訓練收斂性。

## 完整回歸

| 測試 | 輸出字數 | 核心週期 |
|---|---:|---:|
| serial / overlap | 1,536 各 | 9,486 / 8,458 |
| train | 56 | 172 |
| edge，飽和、負數取整、SUM、COPY、SCALE、內積 | 30 | 59 |
| transpose，雙轉置、GEMV、K=1 | 38 | 146 |
| fault1–5，非法操作、維度、越界、別名、事件 | 0 | 各 3 |
| fault6，256 條指令後未 HALT | 1 | 1,282 |

共 3,197 個結果字。各測試的錯誤碼、PC、指令數、運算量與事件符合 C++，所有週期與同拍發射數符合 ModelSim。另以 run.ps1 再載入一次 train.xpu，仍為 172 拍。

## 硬體成本與限制

Quartus Lite 20.1，1,576 / 32,070 ALM、1,527 registers、133 / 397 RAM blocks、5 / 87 DSP。85°C slow setup +5.823 ns，hold +0.306 ns。0 errors、9 warnings，含未使用訊號、截位、連接、LogicLock 授權和未嵌入 bridge.sopcinfo。System Console 實測正常。工具鏈內附的舊 MinGW linker 另有 aligncomm 警告。

保留 [D6 量測](../d6/data/summary.csv) 的 110 MHz、87 DSP、Qwen batch 2 核心 19.24681 tok/s 基準。D6 映像 SHA-256 為 5298CEA4041AA97694E9778B325A31D83990F6B8C34D3A81BD143180617AF441。XPU-0 只有本地 SRAM，尚未移植 Qwen 的 W4 串流、KV cache 或 attention，不計算兩平台的模型速度比。

[實板計數器](data/board.csv) · [讀回結果](data/outputs.csv) · [模擬](data/modelsim.txt) · [Fitter](data/xpu0.fit.summary) · [STA](data/xpu0.sta.summary) · [ISA](ISA.md)
