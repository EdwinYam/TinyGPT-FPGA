# TinyGPT FPGA 控制設計圖

圖以已上板的雙模型 SystemVerilog 設計為準。以下三個版本描述同一套硬體，可依報告需要選擇整體、元件或逐拍視角。

## V1 — 有限狀態機 FSM

- [V1A 系統 FSM（SVG）](v1a_system_fsm.svg) · [PNG](v1a_system_fsm.png)。面板有輸入、推論、播放、暫停四種呈現，由 `busy`、`done`、`paused` 推導。KEY3 可從任一狀態清除。
- [V1B 推論核心 27 狀態（SVG）](v1b_core_states.svg) · [PNG](v1b_core_states.png)。核心實際以單一 `state` 暫存器執行。圖把它分成 embedding、LayerNorm、量化與 GEMV、attention、GELU 與輸出五組。每組的橫向箭頭是完成當前步驟後的路徑，重複、等待及分組轉接條件列在各框下方。空閒狀態 IDLE 見 V1A。

最適合在報告中分成三個控制責任：推論核心負責逐字生成，GEMV 與除法器有各自的累加或倒數控制，跑馬燈根據 `done`、暫停位元與顯示計數器運作。這些控制使用同一個 50 MHz 時脈。

## V2 — 基本邏輯元件資料路徑

- [V2A GEMV 與寫入端（SVG）](v2a_gemv_datapath.svg) · [PNG](v2a_gemv_datapath.png)。標出 Q_SCAN 的最高置位 priority encoder、INT8 tile MUX、首塊／累加 MUX、加法樹、INT32 暫存器和結果寫入 DEMUX。實體 RTL 以 `case(stage)` 及個別 write-enable 實現 DEMUX 的行為。
- [V2B 面板與顯示（SVG）](v2b_panel_datapath.svg) · [PNG](v2b_panel_datapath.png)。標出 KEY0 消抖與邊緣偵測、prompt buffer、ASCII／hex 到七段 decoder、位元組選擇 MUX，以及輸入預覽／跑馬燈畫面的 MUX。

| GEMV stage | 矩陣形狀（列 × 輸入維度） | 每列 16-lane tile 數 | 寫入端 |
| --- | ---: | ---: | --- |
| QKV | 96 × 32 | 2 | 第 0–31 列寫 query，32–63 寫 K cache，64–95 寫 V cache |
| PROJECT | 32 × 32 | 2 | 將 attention projection 加到 hidden residual |
| UP | 128 × 32 | 2 | 寫入 activation buffer，接 GELU |
| DOWN | 32 × 128 | 8 | 將 FFN projection 加到 hidden residual |
| LOGITS | 128 × 32 | 2 | 比較 logit，更新最大值和字元 ID |

## V3 — ASM／ASMD 逐拍圖

- [V3A GEMV ASMD（SVG）](v3a_gemv_asmd.svg) · [PNG](v3a_gemv_asmd.png)。從讀 ROM、送 tile、等待 row_valid、乘 scale 到寫回。清楚標出末 tile 與末 row 如何決定迴圈。
- [V3B 自回歸輸出與跑馬燈（SVG）](v3b_emit_marquee_asmd.svg) · [PNG](v3b_emit_marquee_asmd.png)。左側是 EMIT 如何回填字元，以及第 16 字元如何結束。右側是 reset、有新暫停請求、已暫停、計時到期的優先序。
- [V3C Attention divider ASMD（SVG）](v3c_attention_divider.svg) · [PNG](v3c_attention_divider.png)。顯示逐位除法如何以移位、比較、條件減法形成 48 拍迴圈，完成時回傳單拍 ready。

矩形是狀態框，菱形是判斷框，綠色圓角框是條件資料更新。ASMD 同一狀態下的條件框與條件更新都在該拍內決定，轉移後的下一個狀態框才代表下一拍。

對應 RTL：[推論核心](../rtl/tinygpt_core.sv) · [GEMV](../rtl/gemv_mac16.sv) · [除法器](../rtl/attention_divider.sv) · [板級介面](../rtl/tinygpt_de1.sv) · [跑馬燈](../rtl/story_marquee.sv)
