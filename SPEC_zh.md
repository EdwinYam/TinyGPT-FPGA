# EE P 535 Lab 4 — FPGA TinyGPT Storyteller

[English FSM and datapath diagrams](diagrams/en/README.md)

雙模型版實作規格與操作說明 · 2026-11-19

## 1. 展示目標

使用者在 DE1-SoC 上以二進位輸入英文 prompt，選擇一般版或創意版，並按鍵啟動推論。輸入時，七段顯示器同時預覽目前字元及其 ASCII 十六進位值。推論完成後，六格七段顯示器會循環捲動接出的文字，使用者可以暫停和繼續。

訓練和權重匯出在電腦離線進行。上板後，prompt 儲存、Transformer 推論、下一字元選擇及跑馬燈皆由 FPGA 執行。手動展示僅使用板上的開關、按鍵和顯示器。JTAG 用於載入位元流與自動驗證。

[控制設計圖：FSM、基本邏輯元件與 ASMD](diagrams/README_zh.md)

## 2. 系統規格

| 項目 | 設計規格 |
| --- | --- |
| 開發板與時脈 | DE1-SoC，Cyclone V 5CSEMA5F31C6，單一板載 50 MHz 時脈 |
| 模型 | 單層 character-level Transformer，hidden width 32，2 attention heads，FFN width 128 |
| 模型模式 | 一般版與創意版各有一套片上參數 ROM，共用一套推論資料通路 |
| 字元編碼 | 7-bit ASCII，字元值直接作為 token ID，共 128 個 token |
| 輸入與輸出 | 每次接受 1–48 個 prompt 字元，固定生成 16 個字元，總 context 上限 64 |
| 主要運算 | 16-lane GEMV，signed INT8 權重與 activation，signed INT32 累加 |
| Transformer 流程 | 字元與位置 embedding、LayerNorm、causal attention 與片上 KV cache、殘差、GELU FFN、final LayerNorm、LM head |
| 解碼 | 每一步取最大 logit 對應的字元，回填 context 後繼續生成 |
| 顯示 | HEX5 至 HEX0 共六格。結果由右向左每 0.2 秒捲動一格，16 字元後接 6 格分隔空白，再循環 |
| 暫停 | 凍結目前畫面與捲動位置。再次按鍵從原處繼續 |

```text
SW / KEY → Prompt buffer → 定點 Transformer → Argmax → 16 字元結果
                              ↑                │              │
                 SW[9] 選擇參數 ROM      回填 context       六格跑馬燈
```

## 3. 操作介面

### 輸入控制

| 控制 | 操作 |
| --- | --- |
| SW[7:0] | 設定 8-bit ASCII 值，SW[7] 是最高位。有效範圍 0x00–0x7F，SW[7] 為 1 時該字元無法加入 |
| SW[9] | 0 選一般版，1 選創意版。按 KEY[1] 時鎖存選擇 |
| SW[8] | 保留 |
| KEY[0] | 加入目前的 ASCII 字元。空白也需要按一次 |
| KEY[1] | 有至少一個字元時啟動推論。輸入達 48 字元後，仍可按此鍵開始 |
| KEY[2] | 生成完成後切換暫停和繼續 |
| KEY[3] | 清除 prompt 與結果，回到輸入模式。也可中止進行中的推論 |

### 顯示與狀態

| 狀態 | HEX5:0（由左到右） | LEDR9 | LEDR8 |
| --- | --- | --- | --- |
| 輸入 | HEX5 為目前字元字形，HEX4 留空，HEX3:2 為已加入的字元數（hex），HEX1:0 為目前 ASCII 值（hex） | 滅 | 滅 |
| 推論中 | 暫時維持輸入畫面 | 滅 | 亮 |
| 播放 | 六格一起顯示並捲動生成的文字 | 亮 | 滅 |
| 暫停 | 六格停在目前畫面 | 亮 | 亮 |

LEDR[7:0] 持續反映 SW[7:0]。七段顯示器的字母是近似字形，大小寫共用字形。模型仍依 ASCII 值區分大小寫。空白在畫面上會留一格。

## 4. 實板示範與預期呈現

### 示範 A — 創意版 `the`

1. 按 **KEY[3]** 清除，把 **SW[9] 撥到 1**。
2. 依序設定下表的 SW[7:0]。確認 HEX5 字形與 HEX1:0 的 hex 後，每列按一次 **KEY[0]**。
3. HEX3:2 顯示 `03` 後按 **KEY[1]**。推論完成時 LEDR9 亮，跑馬燈開始播放。
4. 按 **KEY[2]**，確認六格畫面停住且 LEDR8 亮。再按一次，畫面從原處繼續。

| 字元 | SW[7:0] | HEX1:0 | 按 KEY[0] 後的 HEX3:2 |
| --- | --- | --- | --- |
| `t` | `01110100` | `74` | `01` |
| `h` | `01101000` | `68` | `02` |
| `e` | `01100101` | `65` | `03` |

完整接龍是 `the duck wore a hat`。板上捲動的是後續 16 字元，第一格空白以 `␠` 表示：

```text
␠duck␠ → duck␠w → uck␠wo → ck␠wor → …
```

### 示範 B — 其他已驗證輸入

每組輸入前按 KEY[3]。表中的每筆 8-bit 值都需按一次 KEY[0]，最後按 KEY[1]。`␠` 代表畫面上的空格。

| 模式 | Prompt | SW[7:0] 依序設定 | 預期跑馬燈文字 |
| --- | --- | --- | --- |
| 一般版（SW[9]=0） | `Once` | `01001111` `01101110` `01100011` `01100101` | `␠upon a time, th` |
| 創意版（SW[9]=1） | `I w` | `01001001` `00100000` `01110111` | `ill find a star␠` |
| 創意版（SW[9]=1） | `He i` | `01001000` `01100101` `00100000` `01101001` | `s a small frog w` |

同一 prompt 也可重跑兩種模式以比較效果。例如 `The dragon` 在創意版接成 `The dragon forgot his fire`。固定的 16 字元上限可能在句子或單字中間截斷。

## 5. 驗收與實測結果

| 驗收項目 | 2026-11-19 雙模型版結果 |
| --- | --- |
| 輸入與模型切換 | ModelSim 驗證 ASCII hex 與字形同步、SW[9] 選擇與開始後鎖存，以及 KEY[3] 清除 |
| 推論正確性 | ModelSim 與實板 JTAG 各通過 32 組（16 個 prompt × 2 模式），每次比對全部 16 字元，共 512 個字元與定點 Python 參考一致 |
| 跑馬燈 | 實板 JTAG 讀回創意版 `the` 的畫面，確認位置前進、暫停期間畫面保持、繼續後再次前進 |
| 推論延遲 | `the` 為 117,218 cycles（2.344 ms），48 字元測試為 252,623 cycles（5.052 ms），皆生成 16 字元。時間以 50 MHz 計算，不含手動輸入及顯示播放 |
| FPGA 資源 | 4,584 ALM、95 RAM blocks、19 DSP blocks |

一般版在相同的 896 個未見短 prompt 位置上，定點下一字元準確率從舊版的 63.95% 提升到 67.97%。創意版混入 113 則奇幻故事開頭，目標是改善特定主題的展示，通用短 prompt 準確率為 61.72%。部分創意展示 prompt 的開頭曾出現在訓練資料中。

[編譯與重跑說明](README.md) · [實板推論紀錄](storyteller_board_readback.txt) · [跑馬燈驗證紀錄](storyteller_marquee_readback.txt) · [模型比較](runs/storyteller/fixed_comparison.json)


