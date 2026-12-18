# TinyGPT 自動 RTL 搜尋與實板驗證 · 2026-12-15

本輪建議使用 [Divider 12 + 四路 V + 四路 QK](build/s261215165500915980_0_qk4/rtl/tinygpt_core.sv)。[交付用 SOF](evaluation/runs/s261215165500915980_0_qk4/candidate/inference_output/tinygpt_de1.sof) 的 SHA-256 為 977cf35ae15b9a58d431e326ddd926414fbc932e4286734fd573c24006b7ac5d。最後一次已[恢復原始 Lab 4 並讀回 Once 191667 拍](evaluation/runs/s261215165500915980_0_qk4/logs/board/restore-readback.log)，候選沒有留在板上。

## 量測決策

[實測數據](evaluation/runs/search-261215165500915980/ladder.csv) · [統計](evaluation/runs/search-261215165500915980/ladder.json) · [停止狀態](evaluation/runs/search-261215165500915980/search.json)

| 版本 | RTL 平均首字元 | RTL decode 拍/token | FPGA 平均總拍 | FPGA Once | ALM / DSP / M10K | 最差 setup / hold ns | Fmax MHz 慢角 85°C |
|---|---:|---:|---:|---:|---|---|---:|
| gelu_stream | 5875.19 | 2887.29 | 72282.81 | 65667 | 5882 / 28 / 93 | +0.744 / +0.121 | 52.42 |
| + Divider 12 | 5530.56 | 2751.20 | 68808.06 | 60231 | 5874 / 28 / 93 | +0.756 / +0.122 | 52.12 |
| + 四路 V | 5477.56 | 2392.78 | 60511.56 | 55611 | 6003 / 31 / 96 | +1.029 / +0.122 | 53.44 |
| + 四路 QK | 5401.06 | 2220.28 | 56467.56 | 52635 | 5940 / 33 / 98 | +0.871 / +0.121 | 53.15 |

50 MHz evaluation v1 固定 32 組，每組 24 bytes。首字元從接受啟動至第一個 char_valid，decode 只計後續 736 個間隔，FPGA 測啟動到 done，排除輸入及顯示。各對每版五次交錯 Once 的中位數同表內 Once，極差均 0。三對正式比較共 192 筆 FPGA 請求，4,608 bytes 與 192 個總拍數全數吻合。另有四路 V 首次上板的 64 筆正確請求，因恢復失敗未列入統計。每對各 768 個區間逐階段對帳。舊版、輸入快照雜湊、原始日誌和失敗結果均保留。

逐請求平均降幅 21.76%（19.63–24.30%），首字元平均下降 8.07%，decode 平均減少 667.01 拍（23.10%）。相對 gelu_stream 共增加 58 ALM、5 DSP、5 M10K。

1. [Divider 12](evaluation/runs/f03-div12-board/REPORT.md) · [FPGA](evaluation/runs/f03-div12-board/hardware.csv) · [trace 核對](evaluation/runs/f03-div12-board/audit.json)。非負權重乘 signed 24-bit V，分母為權重和且非零。64 × 65535 小於 2^22，分子絕對值小於 2^45。商絕對值至多 2^23，前 24 位為零，分子絕對值高位可直接初始化餘數。每拍兩位，剩餘 12 拍。此假設限於這個 attention 資料域。[10,104 組 RTL 差分測試](evaluation/runs/divider-boundary-1215/logs/divider.log) 包含符號、截斷、邊界與隨機值。平均省 3474.75 拍，配對平均降幅 5.00%。
2. [四路 V](evaluation/runs/retry-20261215T165325047885Z/REPORT.md) · [FPGA](evaluation/runs/retry-20261215T165325047885Z/hardware.csv) · [trace 核對](evaluation/runs/retry-20261215T165325047885Z/audit.json)。Divider 變短後，工廠預測四路 V 每請求省 8296.5 拍，雙路 V 6900.375，四路 QK 4044。選四路 V，依 key 位置低兩位分銀行，並行乘加，有效位遮掉尾組空槽。實測省 8296.5 拍，平均降幅 11.73%。短 context 下除法器仍會令下一通道等待。
3. [四路 QK](evaluation/runs/s261215165500915980_0_qk4/REPORT.md) · [FPGA](evaluation/runs/s261215165500915980_0_qk4/hardware.csv) · [trace 核對](evaluation/runs/s261215165500915980_0_qk4/audit.json)。每 head 的 16 維改成每次 4 維，K 依維度分銀行，48-bit carry-save 加總。context c 時 QK 由 2+16c 降至 2+8c。平均省 4044 拍，降幅 6.62%。

## 失敗與復原

- [第一個 V4](evaluation/runs/s261215163527833036_0_v4/logs/candidate/full.log) 在 Once 第 2 token 未過 golden，沒有燒錄。[額外 trace](evaluation/runs/debug-v4-partial/logs/tail.log) 確認未初始化 RAM 的 X 乘零仍為 X。人工修正生成規則，改以有效位直接選擇零乘積，重啟搜尋。修復提交 e8f4e88。
- 修正版首次上板兩版[64 筆比對](evaluation/runs/s261215163726673174_0_v4/hardware.csv)吻合。原始 [status](evaluation/runs/s261215163726673174_0_v4/status.json) 保留 fail，SLD HUB CLIENT 暫占 JTAG，錯誤 209042。工廠停止，獨立[恢復讀回](evaluation/runs/restore-20261215T165229013898Z/logs/readback.log)通過。之後 [retry_board.py](retry_board.py) 核對原 v1 兩版快照、ModelSim、重測、TimeQuest、SOF 與復原收據，沿用相同模擬及 fit，兩版全部重燒和重測並驗證恢復。僅恢復遇到 209042 時會間隔 5、10、15 秒重試，保留所有失敗日誌。其他硬體錯誤仍停止。
- 續跑可查 [parent](evaluation/runs/retry-20261215T165325047885Z/parent.json)。最終搜尋的 history 只列續跑後新增的 QK4，完整順序見 ladder.csv。四路 V 原失敗紀錄與重測紀錄分開保存。

## 工廠操作

在 lab4/hardware-ablation 執行，需原專案環境、Intel FPGA Lite 20.1 及 Lab 4 恢復映像。先確認沒有其他 JTAG 使用者。每個新 session 的 --board 都需另獲暫時燒錄許可。

~~~powershell
$p = '../tinygpt/.venv/Scripts/python.exe'
& $p evaluate.py --doctor
& $p -m unittest test_factory test_optimize
& $p optimize.py --rounds 1
# 已授權時才執行以下其中一個命令
& $p optimize.py --board
# 從本輪驗證過的 Divider 與 V4 接續搜尋
& $p optimize.py --board --from-div12 --extend retry-20261215T165325047885Z profile-v4-1215
~~~

[控制器](optimize.py) 從 gelu_stream 開始，依指定先做 div12，再以 768 個 interval 的實測 context 分布重算平均每請求可節省拍數。對每一設計，令 g=ceil(c/V 路數)、d=除法迭代數，V 與除法合計為 32(g+1)+32+2(d+1)+30 max(0,d−1−g)。預測未納入資源成本，請依表格自行評估面積取捨。[生成器](generate_rtl.py) 使用可組合 RTL 轉換，選一種 V 寬度並可疊加 QK4。每個候選有新 build、plan、來源提交、v1、post-profile 與證據提交。模型脫離 trace、硬體錯誤或恢復失敗均停止。模擬或時序不過的候選不晉級。必須平均變快且逐組首字元、總拍無退步才保留。未帶 --board 僅為離線結果。已試完支援的變換或達 --rounds 上限便停止，不在背景持續燒錄。新增方向須提供 RTL 轉換、Design.options、對應 phase 成本及測試。原 factory.py 負責早期 GELU 系列的固定重跑。

Git 回退標記為 verified-gelu-stream、verified-div12、verified-div12-v4、verified-div12-v4-qk4。先用 git show TAG:路徑 檢視，或在乾淨工作樹上 git switch -c recovery TAG 開分支。Git 不改板上映像。原始 combined32、evaluation v1 向量及 evaluate.py 保持不變。

## 下一輪可量測方向

最新版 decode 平均 GEMV 527 拍、LayerNorm 483 拍、activation quant 292 拍，首字元 LayerNorm 平均 1861.56 拍。可先檢查 LayerNorm 的統計與輸出管線是否能重疊，保留定點捨入次序。另一項可對照的假設是 24 位商每拍處理三位，12 → 8 次。沿用現有排程預測平均每請求省 2841.375 拍，但組合除法路徑會加長，需新一輪獨立 v1 和時序驗證。兩者都尚未實作。
