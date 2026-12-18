# TinyGPT-FPGA 生成品質基準

[English FSM and datapath diagrams](diagrams/en/README.md)

[最新版系統規格、面板操作與實板示範](SPEC_zh.md)

本目錄實作 Lab 4 的第一階段。ASCII 字元值直接作為 token ID（0–127），context 為 64。模型使用 learned position embedding、causal multi-head attention、pre-LayerNorm、GELU、final LayerNorm，以及和字元 embedding 共用權重的 LM head。

| 設定 | Layers | Width | Heads | FFN |
| --- | ---: | ---: | ---: | ---: |
| baseline | 1 | 32 | 2 | 128 |
| target | 2 | 64 | 4 | 256 |

## 重跑實驗

在這個目錄使用 PowerShell 和 Python 3.12。資料使用 TinyStoriesV2-GPT4 官方 train/valid 檔案的前 4,000,000 / 500,000 bytes，各自保留完整故事後再轉 ASCII。這批資料包含 4,818 篇不同的訓練故事和 622 篇不同的驗證故事。依原始全文比對，兩組沒有重複。兩種模型共用資料、seed、batch size，再分別以 1,500 步與 8,000 步訓練。每次評估固定抽取 32,768 個位置。

```powershell
python -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install 'torch==2.15.0' --index-url https://download.pytorch.org/whl/cpu
$dataset = 'https://huggingface.co/datasets/roneneldan/TinyStories/resolve/b7f09a3de6d26b72b2b927415194b839b91e88b3'
curl.exe --fail --location --range 0-3999999 "$dataset/TinyStoriesV2-GPT4-train.txt" --output train.txt
curl.exe --fail --location --range 0-499999 "$dataset/TinyStoriesV2-GPT4-valid.txt" --output valid.txt
Get-FileHash train.txt,valid.txt
& $python train.py baseline
& $python train.py target
& $python train.py baseline --steps 8000 --output runs/extended
& $python train.py target --steps 8000 --output runs/extended
```

`train.txt` SHA-256 `6F5BC10EF50D0ED986885C92262438373B7EAFF00A8C819C4B0D4D6F762FB4F4`  
`valid.txt` SHA-256 `9E65FFC58B0B42E4772DA999EDB0124721E19781743A76EE1A4FC491876EE86E`

`runs/*.pt` 儲存 FP32 checkpoint，`runs/*.json` 儲存固定驗證窗口的 character perplexity、next-character accuracy，以及每個 prompt 的輸出。`greedy_16` 使用板上規格的 argmax 和 16 字元上限。`greedy_80`、`top8_80` 用於觀察較長輸出，超過 64 字元後會保留最近 64 字元並重編位置。取樣使用 top-k 8、temperature 0.8 與固定 seed。INT8 欄模擬每列權重量化再反量化，運算仍採 FP32。

資料來源 [TinyStories 官方資料集](https://huggingface.co/datasets/roneneldan/TinyStories/tree/b7f09a3de6d26b72b2b927415194b839b91e88b3)。


## 輸入自己的 prompt

```powershell
& ./.venv/Scripts/python.exe generate_story.py runs/extended/target.pt 'Once'
& ./.venv/Scripts/python.exe generate_story.py runs/extended/target.pt 'The little dog' --length 80 --sample
```

預設生成 16 個字元並逐字選 argmax。加入 `--int8-weights` 可試同一個 checkpoint 的 INT8 權重模擬。


## 實測結果

| 訓練步數 | 模型 | FP32 字元困惑度 | FP32 準確率 | INT8 權重模擬困惑度 | INT8 權重模擬準確率 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,500 | baseline | 5.082 | 50.80% | 5.095 | 50.63% |
| 1,500 | target | 4.099 | 56.78% | 4.103 | 56.74% |
| 8,000 | baseline | 4.174 | 56.74% | 4.185 | 56.70% |
| 8,000 | target | 3.148 | 64.46% | 3.149 | 64.45% |

8,000 步後，單層（18,912 參數）和雙層（112,384 參數）都能把 `Once` 接成 `Once upon a time, th`。把輸出延長時，雙層可接出完整的第一句 `Once upon a time, there was a little boy named Tim.`，單層接著重複 `the bird`。雙層也有失敗案例，`A dragon lost` 和 `In the forest` 生成完全相同的 80 字元續寫。雙層的 FP32 與 INT8 權重模擬有 5/6 組 16 字元續寫完全相同。

板上第一版可用單層模型驗證 16 字元續寫和資料通路，雙層可用於後續品質展示。正式下一階段要建立固定點 Python reference，再讓 RTL 對齊每個運算的輸出。

## FPGA 第一階段

從現有 8,000 步的單層 checkpoint 匯出 18,432 個 signed INT8 權重。每列分別取 scale，使用 round-to-nearest、ties-to-even 與 [-127, 127] 範圍。HEX 每行是 row-major 的一組 16 個權重，lane 0 在最低 byte，最後一組未用的 lane 填零。LM head 共用 token embedding 的權重。manifest 提供矩陣形狀、尺度、FP32 bias 和 LayerNorm 參數，以及來源 checkpoint 的 SHA-256。

```powershell
& ./.venv/Scripts/python.exe export_fpga.py
$ms = 'C:/intelFPGA_lite/20.1/modelsim_ase/win32aloem'
& "$ms/vlib.exe" work
& "$ms/vlog.exe" -sv rtl/gemv_mac16.sv rtl/gemv_mac16_tb.sv
& "$ms/vsim.exe" -c -onfinish exit work.gemv_mac16_tb -do 'run -all'
```

`gemv_mac16` 每個 valid cycle 接收一組 16 個權重與 activation，使用 mask 清除無效 lane。外部依列送入 tile，首塊設 first_tile，末塊設 last_tile。末塊在當次上升緣後提供 signed INT32 row_sum 與 row_valid。測試已在 ModelSim 通過，比對 `Once` 末字元的 96 組 QKV 累加值，另涵蓋 signed 極值、mask 和 valid 間斷。

現階段驗證範圍是 INT8 × INT8 → INT32 的 GEMV 累加。下一階段需串起 ROM 讀取與 tile 排程，並定義 scale、bias、requantization 和其餘 Transformer 運算的定點格式。

## DE1-SoC 板上 QKV 自測

`qkv_board_test` 以板載 50 MHz clock 從 ROM 讀取單層模型的 QKV 權重和 `Once` 最後一字元的量化 activation。每列送兩個 16-lane tile，將 96 個 INT32 累加值逐筆和 Python golden vectors 比對。載入 SOF 後自動執行，按住再放開 KEY[0] 可重跑。

| 板上訊號 | 通過狀態 |
| --- | --- |
| LEDR[9] | 亮，已完成 |
| LEDR[8] | 亮，96 筆全對 |
| LEDR[7] | 滅，無錯誤 |
| LEDR[6:0] | `1100000`，即 96 |

在本目錄開 PowerShell，使用 USB-1 的 JTAG 裝置第 2 順位。

```powershell
$q = 'C:/intelFPGA_lite/20.1/quartus/bin64'
& "$q/quartus_sh.exe" --flow compile qkv_board_test
& "$q/quartus_pgm.exe" -c 'DE-SoC [USB-1]' -m jtag -o 'p;output_files/qkv_board_test.sof@2'
& "$q/quartus_stp.exe" -t read_board_qkv.tcl
```

通過時 JTAG probe 回傳 `0x53540360`。

2026-11-19 實測使用 DE-SoC [USB-1] 的 Cyclone V（JTAG ID 0x02D120DD）。Quartus Programmer 回報配置成功，板上 probe 實際回傳 `0x53540360 done=1 pass=1 fail=0 rows=96`。可在 `board_readback.txt` 查看讀回紀錄。

## 完整 TinyGPT 推論

`tinygpt_de1` 是 DE1-SoC 的獨立推論設計。單層、32 hidden、2 heads、64 字元 context、128 ASCII token。輸入最多 16 字元，硬體接著生成 24 字元。FPGA 使用 50 MHz 板載時脈和 on-chip ROM/RAM。JTAG 可選擇用來輸入和讀回結果。

| 控制或顯示 | 功能 |
| --- | --- |
| SW[7:0] | 設置 ASCII，SW[0] 是最低位。只接受 0x00–0x7F。 |
| SW[9] | 在按 KEY[1] 前選擇模型，0 為一般版，1 為創意版。開始後鎖存選擇。 |
| KEY[0] | 每按一次加入一個字元。 |
| KEY[1] | 開始生成 24 字元，完成後自動捲動播放。 |
| KEY[2] | 暫停跑馬燈，再按一次從原處繼續。 |
| KEY[3] | 清除 prompt 和生成結果，也可中止推論。 |
| 輸入模式 HEX1:0 | 目前開關的 ASCII hex。 |
| 輸入模式 HEX3:2 | 已加入的 prompt 長度，以 hex 顯示。 |
| 輸入模式 HEX5 | 目前開關對應的七段字形。 |
| 顯示模式 HEX5:0 | 六位由右向左捲動「輸入的 prompt + 生成的 24 字元」，每 0.4 秒移動一格，之後空 6 格再循環播放。 |
| LEDR[7:0] | SW[7:0] 目前的值。 |
| LEDR[8:9] | LEDR9 亮表示推論完成。完成前 LEDR8 亮表示推論中，完成後 LEDR8 亮表示跑馬燈暫停。 |

手動示範時先按 KEY[3]，再依序輸入 `4F 6E 63 65`，每字元按一下 KEY[0]，最後按 KEY[1]。輸入完成後 HEX3:2 顯示 `04`。生成的 24 字元是 ` upon a time, there was `。跑馬燈先播放輸入的 prompt，開始時顯示 `Once u`，再捲成 `nce up`，接著播放生成的字元。七段顯示用近似字形，不區分英文大小寫。

### 資料通路與定點格式

`integer_model.py` 從單層 checkpoint 匯出 ROM 與測試向量，可用 `--checkpoint` 指定不同權重。Embedding、殘差和投影結果有 10 個小數位。GEMV 使用 signed INT8 權重和以二次冪重新量化的 signed INT8 activation，乘積以 INT32 累加。每列權重 scale 有 20 個小數位，bias 有 10 個小數位。LayerNorm 以變異數指數和 7-bit mantissa 查倒平方根表。Attention 在兩個 head 各做 causal QK dot product、以查表取得 exp、對 V 加權，再用整數除法正規化。KV 保存在片上，每輪只為新增位置執行 QKV。FFN 使用 GELU 查表並接殘差。最後一組 LayerNorm 和 LM head 產生 logits，取 argmax 後將字元回饋到 context。LM head 與 token embedding 的權重來自 checkpoint 的同一張量，板上分別存成 INT8 和 16-bit 定點表。

### 編譯與重跑

```powershell
& ./.venv/Scripts/python.exe integer_model.py --checkpoint runs/storyteller/step_32000.pt --creative-checkpoint runs/storyteller_demo/step_08000.pt
$ms = 'C:/intelFPGA_lite/20.1/modelsim_ase/win32aloem'
& "$ms/vlib.exe" work
& "$ms/vlog.exe" -sv rtl/gemv_mac16.sv rtl/attention_divider.sv rtl/tinygpt_core.sv rtl/tinygpt_core_tb.sv
& "$ms/vsim.exe" -c -onfinish exit work.tinygpt_core_tb -do 'run -all'
& "$ms/vlog.exe" -sv rtl/tinygpt_de1.sv rtl/seg7.sv rtl/ascii_seg7.sv rtl/story_marquee.sv rtl/tinygpt_de1_tb.sv
& "$ms/vsim.exe" -c -onfinish exit work.tinygpt_de1_tb -do 'run -all'
$q = 'C:/intelFPGA_lite/20.1/quartus/bin64'
& "$q/quartus_sh.exe" --flow compile tinygpt_de1
& "$q/quartus_pgm.exe" -c 'DE-SoC [USB-1]' -m jtag -o 'p;inference_output/tinygpt_de1.sof@2'
& "$q/quartus_stp.exe" -t read_board_inference.tcl
& "$q/quartus_stp.exe" -t read_board_marquee.tcl
```

JTAG 測試程式會比對 FPGA 輸出的全部 24 個 byte 並列出 cycle 數。跑馬燈測試的預期畫面是 prompt、24 個生成字元和 6 格空白組成的循環。命令最後另加 `Once 0` 可只跑一般版的這組 prompt，另加 `Once 1` 則只跑創意版。


2026-11-19 實板使用 Cyclone V 的 50 MHz clock。七組 prompt 的 112 個生成字元均與定點 Python reference 完全一致，cycle 數也與 ModelSim 相同。4 字元的 `Once` 輸入完成後花 120,227 cycles（2.405 ms）生成 16 字元。48 字元案例花 252,623 cycles（5.052 ms）。時間只計算推論。Fitter 用量為 4,300 ALM、62 RAM blocks、19 DSP blocks。實板輸出保存在 `inference_readback.txt`。


跑馬燈版已在 DE1-SoC 上載入並驗證。JTAG 讀回的七段畫面與預期字形一致，暫停期間畫面和位置固定，續播後位置繼續前進。第一次全組測試有一組 JTAG 輸入的結果不符。驗證程式改為先送資料再切換請求位元，隨後連續四輪各七組比對均通過。紀錄見 `marquee_readback.txt` 和 `marquee_inference_readback.txt`。



### 一般版與創意版訓練

同一套 INT8 GEMV、定點資料通路及 KV cache 供兩套單層權重使用。輸入與顯示流程如上，`SW[9]` 選擇參數 ROM。一般版從 8,000 步基準續訓 32,000 步，使用官方 TinyStories 訓練檔的前 16,000,000 bytes，並增加句首窗口的取樣與 loss 權重。創意版從一般版再續訓 8,000 步，混入 `creative_stories.txt` 的 113 則英文奇幻開頭。創意版示範的部分 prompt 出現在這批資料裡。

```powershell
$dataset = 'https://huggingface.co/datasets/roneneldan/TinyStories/resolve/b7f09a3de6d26b72b2b927415194b839b91e88b3'
curl.exe --fail --location --range 0-15999999 "$dataset/TinyStoriesV2-GPT4-train.txt" --output train_extended.txt
& ./.venv/Scripts/python.exe finetune.py
& ./.venv/Scripts/python.exe finetune.py --initial runs/storyteller/step_32000.pt --output runs/storyteller_demo --creative creative_stories.txt --creative-weight 1.75 --creative-batch 8 --steps 8000 --interval 2000 --threads 4
& ./.venv/Scripts/python.exe compare_storyteller.py runs/storyteller/step_32000.pt runs/storyteller_demo/step_08000.pt
```

完整訓練檔子集 SHA-256 為 `0E51EB9FBBAEB29E5709E0CCA740BAFABEA0E23FCD32E6AC2EDB20B4C6FA4895`。測試使用原來獨立的 TinyStories 驗證檔。所有輸出都是 argmax 的二十四字元續寫。

| Prompt | SW[9]=0 一般版續寫 | SW[9]=1 創意版續寫 |
| --- | --- | --- |
| `the` | ` bird said, "I want to t` | ` duck wore a hat. It was` |
| `I w` | `ant to the bird said, "I` | `ill find a star and keep` |
| `He i` | `s mom and said, "I will ` | `s a small frog with a ve` |
| `The dragon` | `e the bird the bird said` | ` forgot his fire. The mo` |
| `A little robot` | ` the bird said, "I wante` | ` wore a cape. The went t` |
| `The moon` | ` the ball and said, "I w` | ` winked at me. It had fo` |

在同一批未見句首上，以實際定點運算評估 896 個短 prompt 的下一字元。舊版準確率 63.95%、字元困惑度 3.399。一般版準確率 67.97%、困惑度 2.873。創意版準確率 61.72%、困惑度 4.086，在訓練主題上較常生成有趣字句，但未見的通用短 prompt 上弱於兩個一般 checkpoint。完整比較見 `runs/storyteller/fixed_comparison.json`。

### 2026-12-12 更新：輸入 16 / 輸出 24、跑馬燈包含 prompt

- 輸入上限由 48 改為 16 字元，生成長度由 16 改為 24 字元（總 context 仍 ≤ 64）。
- 跑馬燈先播放輸入的 prompt，再播放 24 個生成字元，接 6 格空白後循環；捲動速度由每格 0.2 秒改為 0.4 秒。
- JTAG `TGPT` probe 由 192 bit 擴為 256 bit 以讀回全部 24 字元；`DISP` probe 由 48 bit 改為 50 bit（offset 擴為 7 bit）。
- 因輸入上限改變，三組測試 prompt 改為 `AAAAAAAAAAAAAAAA`（16 字元上限測試）、`A robot baked`、`At night, bats`。

ModelSim：core 32/32 組、每組 24 字元與定點 reference 一致；板級測試通過空 prompt、第 17 字元拒收、prompt + 24 字元跑馬燈逐格比對、暫停/繼續、循環、模型切換與中止。實板 JTAG 32 組（768 個字元）全部一致，跑馬燈讀回通過。`Once` 生成 24 字元花 191,667 cycles（3.833 ms），16 字元上限案例 240,447 cycles（4.809 ms）。Quartus 用量 5,364 ALM、95 RAM blocks、19 DSP blocks，CLOCK_50 setup slack 1.923 ns、hold slack 0.225 ns。紀錄見 `docs/modelsim-evidence/*-2026-12-12.*`、`inference_readback.txt`、`marquee_readback.txt`。驗證過的位元流另存為 `inference_output/tinygpt_de1_lab4_prompt24_verified.sof`。

以下為 2026-11-19 舊版（輸入 48 / 輸出 16）紀錄。

2026-11-19 雙權重版已上板。ModelSim 和 JTAG 各通過兩個模式的全部 32 組（512 個字元）。實板以創意版 `the` 案例再次驗證六字跑馬燈、暫停及繼續，板上保留該輸出。紀錄見 `storyteller_board_readback.txt` 與 `storyteller_marquee_readback.txt`。Quartus 使用 4,584 ALM、95 RAM blocks、19 DSP blocks。



## Run the packaged ModelSim regressions

From the project root, with ModelSim on PATH, run `vsim -c -do run.do` (or `Run_Simulation.bat` on Windows). The suite runs the attention divider, inference core, DE1-SoC top level, MAC, and QKV board self-test. The top-level test also exercises the marquee and both seven-segment decoders. Run `do compile.do` before using an individual `run_*_tb.do` from the ModelSim console.

Use `inference_output/tinygpt_de1.sof` for the final design. It is identical to `inference_output/tinygpt_de1_lab4_prompt24_verified.sof`; the other bitstreams are earlier or diagnostic builds. See `inference_output/README_SOF.txt` for the list. The report, design diagrams, and ModelSim and board evidence are included in this folder.
