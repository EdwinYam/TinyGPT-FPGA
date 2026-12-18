> 2026-12-15 follow-up: [Autonomous RTL search and verified Divider 12 + V4 + QK4](AUTONOMOUS_SEARCH.md). Earlier results follow.

# TinyGPT FPGA 優化工廠 · 2026-12-15

建議保留 [gelu_stream](build/gelu_stream/rtl/tinygpt_core.sv)。已完成三組相鄰版本實板比較，最後一次[恢復讀回](evaluation/runs/f02-stream-board/logs/board/restore-readback.log)為原始 Lab 4 Once 191,667 拍。板上目前沒有保留候選。

## Evaluation v1

| 版本 | 平均首字元拍數 | 平均 decode 拍/token | FPGA 平均總拍數 | FPGA Once | ALM / DSP / M10K | 最差 setup / hold ns | Fmax MHz (slow 85°C) |
|---|---:|---:|---:|---:|---|---|---:|
| QK2 | 6487.63 | 3234.29 | 80876.25 | 74088 | 5848 / 28 / 93 | +1.392 / +0.122 | 54.55 |
| LayerNorm peak | 6129.19 | 3141.29 | 78378.81 | 71763 | 5871 / 28 / 93 | +0.700 / +0.122 | 52.25 |
| norm_gelu_peak | 6002.19 | 3014.29 | 75330.81 | 68715 | 5867 / 28 / 93 | +0.878 / +0.121 | 53.16 |
| gelu_stream | 5875.19 | 2887.29 | 72282.81 | 65667 | 5882 / 28 / 93 | +0.744 / +0.121 | 52.42 |

固定 50 MHz，32 組 prompt/profile，每組 24 bytes。ModelSim 以 accepted start 到第一個 char_valid 算首字元，後續 736 個間隔算 decode。FPGA 量 start 到 done，不含手動輸入與顯示。每組 A/B 各五次交錯重測 Once，總拍中位數均與表中 Once 相同，最大減最小均為 0。三組共 192 次 JTAG 請求（含重複的比較版），4,608 bytes 與所有總拍數完全吻合。每組均完成原始映像恢復驗證。

相較 QK2，首字元平均拍數下降 9.44%，decode 每 token 減 347 拍。逐請求先算總拍降幅再平均為 10.66%（9.85–11.49%）。相較交接時的 LayerNorm，兩個新改動每組共減 6,096 拍，增加 11 ALM。[合併表](evaluation/runs/f02-stream-board/ladder.csv) · [跨版本統計](evaluation/runs/f02-stream-board/ladder.json)

## 逐項證據

1. [QK2 → LayerNorm](evaluation/runs/f00-norm-board/REPORT.md) 每個 normalized vector 省 31 拍，decode 省 93 拍。沿用 v1 已核對的 QK2 baseline fit。平均總拍下降 3.09%。[FPGA 64 筆](evaluation/runs/f00-norm-board/hardware.csv)
2. [LayerNorm → peak](evaluation/runs/f01-gelu/REPORT.md) 在 GELU_SAVE 暫存真正寫回的值，正向超界保留原值，負向超界取零，其餘取 LUT。下一拍更新峰值，最後只需一拍。decode 量化 419 → 292 拍，平均總拍下降 3.91%。離線 fit 報告保留原狀，後續用同一對 SOF 接續執行 v1 run_board。[續跑狀態](evaluation/runs/20261215T161017732336Z-board/status.json) · [FPGA 64 筆](evaluation/runs/20261215T161017732336Z-board/hardware.csv)
3. [Peak → stream](evaluation/runs/f02-stream-board/REPORT.md) 對齊 LUT、原值與目的位址，一拍預讀後連續寫 128 筆。GELU 256 → 129 拍，平均總拍下降 4.07%。128 × 32 activation RAM 仍用 1 個 M10K。[FPGA 64 筆](evaluation/runs/f02-stream-board/hardware.csv) · [逐階段核對](evaluation/runs/f02-stream-board/audit.json)

每對各 768 個區間的 phase 差異與預測完全一致，其他階段不變。v1 測試覆蓋有限，未做全輸入形式證明。各版本獨立 trace 位於 evaluation/runs/profile-{qk2-1215,norm-1215b,gelu-1215,stream-1215}。主機負載會影響編譯時間，這裡比較的是同步時脈拍數。

## 重跑與回退

從 lab4/hardware-ablation 執行。依賴原有 tinygpt 虛擬環境、Intel FPGA Lite 20.1 和原始 Lab 4 專案。Git 僅管理 hardware-ablation。現有候選已簽入，不需重建。每輪使用新目錄。未另行授權時只執行離線命令。

~~~powershell
$p = '../tinygpt/.venv/Scripts/python.exe'
& $p evaluate.py --doctor
& $p -m unittest test_factory
& $p factory.py stream
# 每次 session 取得臨時燒錄授權後才可用 --board
& $p factory.py chain --board
# 僅從已保存的三組證據重算表格，不碰 JTAG
& $p ladder.py f00-norm-board f01-gelu+20261215T161017732336Z-board f02-stream-board
~~~

factory.py 可選 norm、peak、stream 或依序執行 chain。預設自動提交該輪證據，失敗停止，--no-archive 可停用提交。鏈結模式依序跑既有候選，輸出下一項排序，不會自動產生任意 RTL 或排程未來燒錄。本輪以個別 v1 命令執行，另跑 profile、audit、archive 與 ladder。若先前僅完成 fit，resume_board.py RUN_NAME 預設只預檢，授權後加 --board。中斷時先查 status.json、restore 與 evaluation/.jtag.lock。

Git 標記 pre-factory、verified-norm、verified-gelu-peak、verified-gelu-stream 對應本機快照。以 git show TAG:build/版本/rtl/tinygpt_core.sv 查看舊版。回退測試可直接用舊版 build 名稱作 baseline。要還原整份程式可在乾淨工作樹上用 git switch -c recovery TAG，原 master 保留。Git 切換不會改變 FPGA。原始向量、combined32 與 v1 runner 未修改。

## 下一輪

[排程模型](schedule_model.py) 在 768 個區間均符合 weighted_v + divider_control。令 c 為 context 長度，d 為除法迭代數，總拍為 32(c+1)+32+2(d+1)+30 max(0,d−1−c)。兩個 head 各有 15 個相鄰通道可重疊。c 小於 23 時加快 V 多半只增加等候。首字元仍以 LayerNorm 為主，decode 以 weighted V 為主（722 拍），不能直接把這 722 拍全算成可省時間。

[下一項排序](evaluation/runs/profile-stream-1215/next.json) 以平均每請求的預測節省量比較單一變因。優先測 24 → 12 次迭代的 divider（3,474.75 拍），其次測雙位置 V（2,308.5 拍）。前者假定同樣的啟動與排空開銷。V 為 signed 24-bit，權重非負，若分母非零且累加不溢位，商的絕對值至多 2^23。可研究用分子絕對值的高位初始化餘數，跳過商的前導零。先確認負值截斷、極值、分母與 48-bit 累加邊界，再做獨立 v1 實驗。這些是模型預測，尚無新 RTL 或實板成績。

[Pstack](https://github.com/backnotprop/pstack/tree/cc58f4ecda4c3206af0026671521da066ff549f8/skills) 的 [60 項適用性盤點](pstack.csv) 記載版本、檔案雜湊和對應檢查。用 scan_pstack.py 指向該 checkout 可重新產生。與本案無關的 UI、影片、角色設定及形式驗證等未執行。
