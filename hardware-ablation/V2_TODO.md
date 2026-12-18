# TinyGPT V2 研究 TODO 與 DE1-SoC 容量預算

2026-12-15 · 除 V1 與 SDRAM 獨立基準外均為規劃與估算。保留 V1 golden，另建 V2 參考模型及測試。

| 狀態 | 階段 | 工作 | 研究目的 |
|---|---|---|---|
| [x] | V1 | 保留 gelu_stream 與 [實板紀錄](FACTORY.md) | 已驗證硬體基準 |
| [ ] | V1.5 | 多層化、可配置模型參數、共用運算引擎 | 建立通用推論平台 |
| [ ] | V2 | RMSNorm、RoPE、SwiGLU、GQA | 接軌現代 Transformer |
| [ ] | V2.1 | INT4 權重、KV 量化 | 記憶體效率 |
| [ ] | V2.2 | 外接 SDRAM、雙緩衝、量測連續讀與讀寫混合頻寬 | 找出頻寬瓶頸 |
| [ ] | V2.3 | Streaming / FlashAttention | Attention IO 效率 |
| [ ] | V3 | 多 token GEMM，先做 4 路 | 平行驗證基礎 |
| [ ] | V3.1 | Speculative decoding | 提升實際接受 token 吞吐量 |
| [ ] | V3.2 | Self-speculative、early exit | 動態計算量 |

## 起點與容量

[Terasic 板卡](https://www.terasic.com.tw/cgi-bin/page/archive.pl?Language=English&No=836&PartNo=2) 有 FPGA 端 64 MiB x16 SDRAM，HPS 端另有 1 GiB DDR3，以下不使用 HPS。以 [Quartus 實際器件報告](evaluation/runs/f02-stream-board/candidate/inference_output/tinygpt_de1.fit.summary) 為準，V1 使用 5882/32070 ALM、28/87 DSP、93/397 M10K。397 個 M10K 原始容量 496.25 KiB。V2 共用單套分時運算引擎，實際 RAM 排列、埠數、時序和資源待 fit。

V2-M 採 d=128、FFN=352、Q/KV heads=4/2、head_dim=32、vocab=1024、無 bias、共享 embedding 和 LM head、兩次 RMSNorm/層與末端 RMSNorm。L 為層數，T 為總 context，含新生成與暫存候選。

- 每層參數 2×128² + 2×128×64 + 3×128×352 + 2×128 = 184,576。
- 總參數 P = 131,200 + 184,576 L。INT8 KV bytes = 128 LT。
- 6 層 P=1,238,656。T=512 時 W8 + KV8 共 1,631,872 bytes。T=1024 時共 2,025,088 bytes。
- 片上先分 320 KiB 給常駐權重與 KV，其餘預留運算緩衝、LUT、banking 與碎片。T=512 時 W8 連一層都放不下，理想 W4 可放一層。若權重在外部，320 KiB 可放 5 層 T=512 的 KV，六層需分塊或縮短 context。
- 外部先分 48 MiB 給 target 權重與 KV，另外 16 MiB 給 draft、量化尺度、工作區與對齊。上限取 floor((48×2²⁰ − 131200 b)/(184576 b + 128 T))，b=1 或 0.5 byte。W4 假設全權重理想打包。以下僅為容量，不保證速度、精度或可合成。

| T | W8/KV8 層數 | 參數 M | W4/KV8 層數 | 參數 M |
|---|---:|---:|---:|---:|
| 512 | 200 | 37.05 | 318 | 58.83 |
| 1024 | 159 | 29.48 | 225 | 41.66 |
| 2048 | 112 | 20.80 | 141 | 26.16 |
| 4096 | 70 | 13.05 | 81 | 15.08 |

## 先測頻寬再定層數

每個普通 decode token 從 SDRAM 讀一遍權重及有效 KV，假設 GQA 共用讀取。每秒 token 上限約為有效 bytes/s 除以 (bP + 128LT)。未含 KV 寫回、額外搬移與運算。假設 SDRAM 介面 100 MHz × 16 bit，峰值 200 MB/s，取有效 100 MB/s 示範，尚未量測。T=512、W8、20 token/s 的純頻寬上限為 19 層，10 token/s 為 39 層。先做 6 層，再測 12、16、24 層。已完成獨立測試，以下列結果更新頻寬假設。

## 驗收實驗

- [ ] 先做 6 層 W8A8/KV8、512 context，保留 1024/2048 索引空間。用相同 tokenizer 與資料訓練，保留定點 reference，記錄 perplexity。
- [ ] Prefill 比較逐 query、相同分塊但分離 softmax、融合 online softmax。掃 T=128/256/512/1024/2048，Q tile=4/8/16，KV tile=32/64。三角遮罩一致，量 TTFT、外部 bytes、片上峰值與輸出誤差。Decode 另測 KV 分塊與歸併。
- [ ] Speculative 先以 n-gram 或獨立小 draft 建基準，再訓練第 2 層 exit。掃 K=1/2/4，記錄實際驗證位置數、draft 成本、接受長度、rollback、每輪提交 token、每提交 token 的總週期。4 路遇到 K+1=5 個位置要計入第二批。貪婪解碼逐 token 核對 target，測全收、首位拒絕、中途拒絕與 context 邊界。
- [ ] 每版記錄頻寬、cycles、DSP/ALM/M10K、50 MHz setup/hold、首 token 和持續吞吐量。多組未參與訓練的 prompt，分開報模擬、fit、板測。

參考 [FlashAttention](https://arxiv.org/abs/2205.14135) · [Speculative decoding](https://arxiv.org/abs/2211.17192) · [LayerSkip](https://arxiv.org/abs/2404.16710)

## SDRAM 實測更新

- [x] [100 MHz 實板測試](sdram-benchmark/README.md) 五輪零錯誤。1024/128/32 B 讀取分別 191.76/148.84/84.21 MB/s。前文 100 MB/s 保留為原始假設。
- [ ] 驗證 100 MHz SDRAM → FIFO → 50 MHz、4 權重 × 4 token MAC。量 DMA 效率和實際 KV 存取，補外部時序約束。

## V2 串流 MAC 實板決策

- [x] [4/8 lane 交替五輪](mac-benchmark/README.md) 單 token INT8 基準選 4 條權重 lane，191.671 MB/s、95.84% 利用率。
- [ ] 4 條權重廣播給 1/2/4 tokens，加入逐列歸約與寫回，量有效 MAC/s、stall 與速度。外部 I/O 時序約束和 W4 仍待驗證。

## 多 token 重用實測

- [x] [4×1、4×2、4×4 實板報告](reuse-benchmark/README.md) 各五輪。三版均 191.671 MB/s、95.84% 利用率、90,068 等待拍。4×4 達 766.684 MMAC/s，958 ALM、16 DSP、12 M10K。
- [ ] V2 採 4 條 INT8 權重 lane，下一版以 4×4 加入可載入 activation、逐列歸約、寫回與單 token 模式。分開量完整 GEMV/GEMM 和 speculative verification。

## GEMV / GEMM 矩陣實測

- [x] [三版 × 三種矩陣 × 五組輸入](gemm-benchmark/README.md) 完成 activation RAM、逐列歸約、重量化及輸出 RAM。21,280 個輸出通過。4×4 達 618.85–705.60 MMAC/s，1300 ALM、16 DSP、23 M10K。
- [ ] 整合可載入模型權重與逐層 scale，測連續指令預取、縮短首塊等待及單一 SOF 動態切換 token 數。
