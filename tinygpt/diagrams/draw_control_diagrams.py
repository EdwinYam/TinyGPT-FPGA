from pathlib import Path
import html
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
FONTS = Path("C:/Windows/Fonts")
INK = "#17304a"
SECOND = "#465f79"
EDGE = "#294a67"
ACCENT = "#176a77"
COLORS = {
    "state": "#e6f1fc", "decision": "#fff2ce", "action": "#e0f4e9",
    "mux": "#e9e5fb", "mux_left": "#e9e5fb", "terminal": "#eef2f6", "panel": "#f5f9fd",
}


@lru_cache
def font(size, bold):
    return ImageFont.truetype(str(FONTS / ("msjhbd.ttc" if bold else "msjh.ttc")), 2 * size)


class Chart:
    def __init__(self, file, width, height, title, subtitle):
        self.file = file
        self.im = Image.new("RGB", (2 * width, 2 * height), "white")
        self.d = ImageDraw.Draw(self.im)
        self.svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
                    '<rect width="100%" height="100%" fill="white"/>']
        self.text(42, 45, title, 32, bold=True, left=True)
        self.text(43, 88, subtitle, 17, left=True, color=SECOND)

    @staticmethod
    def scaled(points):
        return [(round(x * 2), round(y * 2)) for x, y in points]

    def text(self, x, y, words, size=18, *, bold=False, left=False, color=INK):
        lines = words.split("\n")
        for i, line in enumerate(lines):
            yy = y + (i - (len(lines) - 1) / 2) * (size + 6)
            self.d.text((2*x, 2*yy), line, font=font(size, bold), fill=color, anchor="lm" if left else "mm")
            self.svg.append(f'<text x="{x}" y="{yy}" text-anchor="{"start" if left else "middle"}" '
                            f'dominant-baseline="central" font-family="Microsoft JhengHei, Segoe UI, sans-serif" '
                            f'font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}">{html.escape(line)}</text>')

    def polygon(self, points, fill, stroke=EDGE):
        self.d.polygon(self.scaled(points), fill=fill, outline=stroke, width=4 if stroke else 1)
        values = " ".join(f"{x},{y}" for x, y in points)
        self.svg.append(f'<polygon points="{values}" fill="{fill}" stroke="{stroke or "none"}" stroke-width="2"/>')

    def box(self, x, y, w, h, words="", kind="state", size=17):
        color = COLORS[kind]
        if kind == "decision":
            self.polygon([(x+w/2,y),(x+w,y+h/2),(x+w/2,y+h),(x,y+h/2)], color)
        elif kind == "mux_left":
            self.polygon([(x+w,y),(x,y+h*0.21),(x,y+h*0.79),(x+w,y+h)], color)
        elif kind == "mux":
            self.polygon([(x,y),(x+w,y+h*0.21),(x+w,y+h*0.79),(x,y+h)], color)
        else:
            radius = {"terminal": 20, "action": 16, "panel": 12}.get(kind, 0)
            self.d.rounded_rectangle((2*x,2*y,2*(x+w),2*(y+h)), radius=2*radius,
                                     fill=color, outline=EDGE, width=4)
            self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" '
                            f'rx="{radius}" fill="{color}" stroke="{EDGE}" stroke-width="2"/>')
        if words:
            self.text(x+w/2, y+h/2, words, size, bold=kind in ("state", "mux", "mux_left"))

    def arrow(self, *points, label=None, at=None, arrow=True, color=EDGE):
        self.d.line(self.scaled(points), fill=color, width=4, joint="curve")
        self.svg.append('<polyline points="' + " ".join(f"{x},{y}" for x,y in points) +
                        f'" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>')
        if arrow:
            x, y = points[-1]
            px, py = points[-2]
            a = math.atan2(y-py, x-px)
            self.polygon([(x,y),(x-10*math.cos(a-.44),y-10*math.sin(a-.44)),
                          (x-10*math.cos(a+.44),y-10*math.sin(a+.44))], color, None)
        if label:
            if at is None:
                x, y = points[0]
                px, py = points[-1]
                at = ((x+px)/2, (y+py)/2-12)
            self.text(*at, label, 14, color=ACCENT)

    def save(self):
        self.im.save(OUT / f"{self.file}.png", optimize=True)
        (OUT / f"{self.file}.svg").write_text("\n".join([*self.svg, "</svg>"]), encoding="utf-8")


def system_fsm():
    c = Chart("v1a_system_fsm", 1420, 780, "V1A  系統控制 FSM", "50 MHz 單時脈。面板狀態由 busy、done、paused 推導，推論狀態細節見 V1B。")
    c.text(45, 135, "面板／顯示狀態", 20, bold=True, left=True, color=ACCENT)
    for x, text in ((65,"INPUT\nHEX 顯示字形、長度及 hex"),(415,"INFERENCE\nLEDR8 = 1"),
                    (765,"SCROLL\nLEDR9 = 1"),(1115,"PAUSED\nLEDR9 = LEDR8 = 1")):
        c.box(x,170,240,82,text)
    c.arrow((305,211),(415,211),label="KEY1 + 有 prompt",at=(360,184))
    c.arrow((655,211),(765,211),label="done",at=(710,192))
    c.arrow((1005,195),(1115,195),label="KEY2",at=(1060,180))
    c.arrow((1115,231),(1005,231),label="KEY2",at=(1060,249))
    c.arrow((113,252),(113,300),(258,300),(258,252),label="KEY0：ASCII 合法且長度 < 16",at=(186,321))
    c.text(980,310,"KEY3 / reset：任一狀態回 INPUT，清除 prompt、結果及播放位置。",16,color=SECOND)
    c.text(45, 371, "推論 FSM 高階流程", 20, bold=True, left=True, color=ACCENT)
    xs=(65,310,565,820,1075)
    for x, t in zip(xs,("IDLE\n收 prompt、鎖存 profile","PREFILL\nEmbedding → LN → QKV",
                       "ATTENTION\n查快取 K/V 並計算注意力","FFN + LM HEAD\n殘差、LayerNorm、argmax","EMIT\nchar_valid，寫入結果")):
        c.box(x,420,210,86,t,size=15)
    for a,b in zip(xs,xs[1:]):
        c.arrow((a+210,463),(b,463))
    c.arrow((1180,506),(1180,576),(418,576),(418,506),label="未滿 24 字元：回填 token，再算新增位置的 QKV",at=(800,560))
    c.arrow((1230,506),(1230,682),(170,682),(170,506),label="第 24 字元：busy ← 0、done ← 1，回 IDLE；KEY3 後可再輸入",at=(680,660))
    c.text(45,735,"PREFILL 首次掃描 1–16 個 prompt 位置。後續沿用既有 KV cache，只處理新增 token。",17,left=True,color=SECOND)
    c.save()


def micro_fsm():
    c = Chart("v1b_core_states", 1550, 1090, "V1B  推論核心狀態拆解", "各框使用 RTL 狀態名。五組是閱讀用分區，tinygpt_core 內實作為同一個 state register。")
    groups = [
        (141,"A  Embedding",["EMB_TOKEN","EMB_POS","EMB_SAVE"],
         "32 維完成 → B／norm_stage=0。其餘：index++ → EMB_TOKEN。"),
        (291,"B  LayerNorm",["N_SUM","N_VAR","N_INDEX","N_WAIT","N_MUL","N_WRITE"],
         "N_SUM、N_VAR 各掃 32 維。N_WRITE 逐維回 N_WAIT，完成後 → C／QKV、UP 或 LOGITS。"),
        (441,"C  Quantization / GEMV",["Q_SCAN","Q_PACK","G_FETCH","G_SEND","G_SCALE","G_STORE"],
         "Q_SCAN/Q_PACK 逐元素；非末 tile → G_FETCH；G_SCALE 等 row_valid；G_STORE 非末 row → G_FETCH。"),
        (591,"D  Attention",["K_FETCH","K_ADD","E_FETCH","E_SAVE","V_FETCH","V_ADD","DIV_START","DIV_WAIT"],
         "K_ADD 逐 lane/位置算分數；E_SAVE 逐位置存 exp；V_ADD 逐位置累加；DIV_WAIT 完成一個 V 維度。"),
        (741,"E  GELU / 自回歸輸出",["GELU_FETCH","GELU_SAVE","EMIT"],
         "GELU_SAVE 逐維回 GELU_FETCH，128 維完成 → C／DOWN。EMIT 未滿 24 → A；滿 24 → IDLE。"),
    ]
    for y,title,states,note in groups:
        c.box(40,y,1470,138,kind="panel")
        c.text(58,y+24,title,18,bold=True,left=True,color=ACCENT)
        step=min(200, 1408//len(states))
        for i,s in enumerate(states):
            x=60+i*step
            c.box(x,y+49,step-28,42,s,size=14)
            if i and s!="EMIT":
                c.arrow((x-28,y+70),(x,y+70))
        c.text(60,y+116,note,15,left=True,color=SECOND)
    c.box(40,903,1470,143,kind="panel")
    c.text(60,927,"結束條件與分區轉接",18,bold=True,left=True,color=ACCENT)
    for i,t in enumerate((
        "G_STORE：QKV 未到最後 prompt 位置 → A；QKV 已到最後位置 → D；PROJECT → B／norm_stage=1。",
        "G_STORE：UP → E／GELU_FETCH；DOWN → B／norm_stage=2；LOGITS → E／EMIT。",
        "DIV_WAIT：div_ready 後，還有 lane → V_FETCH；還有 head → K_FETCH；兩個 head 完成 → C／PROJECT。",
        "旁路控制：divider 以 remaining 計 48 次後發出 ready；GEMV 累加器由 tile_valid / first_tile / last_tile 控制。",
    )):
        c.text(60,953+i*23,t,15,left=True,color=SECOND)
    c.save()


def datapath():
    c = Chart("v2a_gemv_datapath", 1460, 850, "V2A  GEMV 資料通路與課堂基本模塊", "stage decoder 選參數範圍與結果寫入端。所有線性層共用同一組 16-lane GEMV。")
    c.box(65,150,167,68,"stage register")
    c.box(320,150,192,68,"stage decoder")
    c.box(611,150,245,68,"base / row_count / last_tile")
    c.box(984,150,380,68,"地址產生\nbase + row × tiles_per_row + tile")
    for p,q in ((232,320),(512,611),(856,984)):
        c.arrow((p,184),(q,184))
    c.box(984,285,380,70,"模型 ROM\n{selected_profile, address}")
    c.arrow((1174,218),(1174,285))
    c.box(65,285,296,70,"Q_SCAN / Q_PACK\nmax → priority encoder → shift")
    c.box(425,285,178,70,"tile 選擇 MUX","mux")
    c.arrow((361,320),(425,320))
    c.box(688,285,210,70,"16 × signed multiplier\n＋加法樹")
    c.arrow((603,320),(688,320),label="16 × INT8",at=(646,304))
    c.arrow((984,320),(898,320),label="ROM 權重",at=(938,304))
    c.box(689,432,209,72,"32-bit 加法器\nacc + tile_sum")
    c.box(360,432,201,72,"first_tile MUX\n首塊直入／其餘累加","mux_left",14)
    c.box(65,432,179,72,"INT32 acc register")
    c.arrow((793,355),(793,432))
    c.arrow((688,460),(561,460))
    c.arrow((360,468),(244,468))
    c.arrow((154,504),(154,544),(793,544),(793,504),label="acc 回饋到加法器",at=(480,562))
    c.arrow((730,355),(730,390),(577,390),(577,449),(561,449),label="tile_sum 直通",at=(648,378))
    c.box(978,432,386,72,"row_sum register\ntile_valid && last_tile")
    c.arrow((294,468),(294,404),(1170,404),(1170,432),label="next_sum",at=(1016,390))
    c.box(1039,610,325,63,"乘 per-row scale、移位、加 bias")
    c.arrow((1170,504),(1170,610))
    c.box(695,610,220,63,"寫入端 decoder\nDEMUX 概念")
    c.arrow((1039,642),(915,642))
    outputs=((55,"QKV → query / KV"),(350,"PROJECT / DOWN → hidden"),(645,"UP → act"),(940,"LOGITS → compare / best"))
    for x,t in outputs:
        c.box(x,743,260,54,t,"action",14)
        c.arrow((805,673),(805,713),(x+130,713),(x+130,743))
    c.text(49,828,"RTL 使用 case(stage) 與 write-enable 選寫入端。此處 DEMUX 是教學等效圖。",15,left=True,color=SECOND)
    c.save()


def interface():
    c=Chart("v2b_panel_datapath",1420,790,"V2B  面板輸入與七段跑馬燈","MUX、decoder、暫存器與計數器。右側兩種畫面共用 HEX5 到 HEX0。")
    c.box(55,145,180,58,"SW[7:0]")
    c.box(310,132,228,62,"ASCII → 7-seg decoder")
    c.box(310,242,228,62,"2 × hex → 7-seg")
    c.box(55,355,180,62,"KEY0\n同步、消抖、邊緣")
    c.box(310,355,228,62,"prompt buffer + count")
    c.box(310,457,228,62,"2 × count hex decoder")
    c.box(630,225,209,126,"輸入畫面拼接\n字形 / 空白 / 長度 / hex","terminal")
    c.arrow((235,166),(310,166))
    c.arrow((265,166),(265,273),(310,273))
    c.arrow((265,273),(265,368),(310,368))
    c.arrow((235,395),(310,395))
    c.arrow((424,417),(424,457))
    c.arrow((538,166),(576,166),(576,245),(630,245))
    c.arrow((538,273),(630,273))
    c.arrow((538,489),(610,489),(610,327),(630,327))
    c.box(55,600,180,60,"KEY2 → paused FF")
    c.box(310,600,228,60,"2.5 Hz tick → offset 計數器")
    c.arrow((235,630),(310,630),label="暫停時保持",at=(273,613))
    c.box(630,600,209,60,"6 × byte MUX\n結果 byte 或空白","mux",14)
    c.arrow((538,630),(630,630),label="offset",at=(584,614))
    c.box(630,468,209,58,"24-byte 結果暫存器")
    c.arrow((734,526),(734,600),label="story",at=(760,560))
    c.box(908,590,174,80,"6 × ASCII\n七段 decoder")
    c.arrow((839,630),(908,630))
    c.box(1134,290,111,128,"顯示\nMUX","mux")
    c.arrow((839,287),(987,287),(987,315),(1134,315),label="done=0",at=(1055,300))
    c.arrow((1082,630),(1105,630),(1105,395),(1134,395),label="done=1",at=(1068,413))
    c.box(1284,320,102,67,"HEX5:0")
    c.arrow((1245,354),(1284,354))
    c.text(48,738,"ASCII decoder 與 hex decoder 產生 active-low 七段訊號。按鍵不直接當作時脈。",16,left=True,color=SECOND)
    c.save()


def asmd_gemv():
    c=Chart("v3a_gemv_asmd",1340,1100,"V3A  GEMV ASMD","矩形為狀態，菱形為條件，圓角為條件資料更新。同一狀態的判斷與條件更新屬於同一拍。")
    c.box(512,132,316,52,"從 Q_PACK 結尾進入：row=0, tile=0","terminal",15)
    c.box(512,220,316,62,"G_FETCH\n擷取目前 tile 的 ROM 資料",size=16)
    c.arrow((670,184),(670,220))
    c.box(512,321,316,64,"G_SEND\ntile_valid=1；MAC 更新 acc",size=16)
    c.arrow((670,282),(670,321))
    c.box(565,417,210,92,"末 tile？","decision")
    c.arrow((670,385),(670,417))
    c.box(128,434,258,57,"tile ← tile + 1","action")
    c.arrow((565,463),(386,463),label="否")
    c.arrow((128,463),(88,463),(88,251),(512,251))
    c.box(512,542,316,64,"G_SCALE\n等待 MAC 的 row_valid",size=16)
    c.arrow((670,509),(670,542),label="是",at=(694,525))
    c.box(560,637,220,90,"row_valid？","decision")
    c.arrow((670,606),(670,637))
    c.arrow((780,682),(1000,682),(1000,574),(828,574),label="否：留在 G_SCALE",at=(906,668))
    c.box(493,756,354,56,"scaled_sum ← row_sum × weight_scale","action",15)
    c.arrow((670,727),(670,756),label="是",at=(694,741))
    c.box(493,840,354,65,"G_STORE\nshift + bias；依 stage 寫入／更新 best",size=15)
    c.arrow((670,812),(670,840))
    c.box(565,931,210,88,"末 row？","decision")
    c.arrow((670,905),(670,931))
    c.box(128,949,258,54,"row ← row + 1；tile ← 0","action",15)
    c.arrow((565,975),(386,975),label="否")
    c.arrow((128,975),(52,975),(52,232),(512,232))
    c.box(969,947,327,58,"轉接下一段，見 V1B","terminal",16)
    c.arrow((775,975),(969,975),label="是")
    c.text(45,1065,"每列 2 個 tile，FFN down projection 每列 8 個 tile。MAC 的首 tile 會覆蓋上一列累加值。",16,left=True,color=SECOND)
    c.save()


def asmd_emit():
    c=Chart("v3b_emit_marquee_asmd",1500,850,"V3B  自回歸輸出與跑馬燈 ASMD","左側是推論核心最後一拍的分支。右側是與推論同時運作的顯示控制。")
    c.box(35,132,680,650,kind="panel")
    c.box(750,132,715,650,kind="panel")
    c.text(58,159,"推論核心",19,left=True,bold=True,color=ACCENT)
    c.text(777,159,"跑馬燈",19,left=True,bold=True,color=ACCENT)
    c.box(214,198,323,84,"EMIT\noutput_char ← best；char_valid ← 1\nemitted ← emitted + 1",size=15)
    c.box(248,345,254,100,"emitted == 23？","decision")
    c.arrow((375,282),(375,345))
    c.box(66,502,261,94,"tokens[position+1] ← best\nposition／last_position 加 1\nindex ← 0","action",14)
    c.box(428,502,256,76,"busy ← 0\ndone ← 1","action",15)
    c.arrow((248,395),(196,395),(196,502),label="否",at=(172,447))
    c.arrow((502,395),(556,395),(556,502),label="是",at=(583,447))
    c.box(82,659,228,50,"EMB_TOKEN","terminal")
    c.box(448,659,216,50,"IDLE","terminal")
    c.arrow((196,596),(196,659))
    c.arrow((556,578),(556,659))
    c.box(990,198,246,94,"done 且無 reset？","decision")
    c.box(782,210,168,69,"清零 timer、\noffset、paused","action",14)
    c.arrow((990,245),(950,245),label="否",at=(971,224))
    c.box(990,337,246,94,"toggle_pause？","decision")
    c.arrow((1113,292),(1113,337),label="是",at=(1135,315))
    c.box(1272,351,168,62,"paused ← !paused","action",14)
    c.arrow((1236,384),(1272,384),label="是",at=(1254,364))
    c.box(990,480,246,94,"paused？","decision")
    c.arrow((1113,431),(1113,480),label="否",at=(1135,455))
    c.box(1272,500,168,54,"保持畫面及 timer","action",14)
    c.arrow((1236,527),(1272,527),label="是",at=(1254,508))
    c.box(990,610,246,94,"timer 到期？","decision")
    c.arrow((1113,574),(1113,610),label="否",at=(1135,593))
    c.box(780,624,181,66,"timer ← timer + 1","action",14)
    c.arrow((990,657),(961,657),label="否",at=(976,636))
    c.box(1274,622,167,70,"timer ← 0\noffset ← (offset+1)\nmod (P+30)","action",12)
    c.arrow((1236,657),(1274,657),label="是",at=(1255,637))
    c.text(778,742,"每個分支處理後，下一個 50 MHz clock 再從頂端判斷。",15,left=True,color=SECOND)
    c.text(43,812,"emitted 比較使用更新前的值。第 24 個字元照樣送出，done 同拍置位。",16,left=True,color=SECOND)
    c.save()


def asmd_divider():
    c = Chart("v3c_attention_divider", 1340, 914, "V3C  Attention divider ASMD",
              "每個 head 的每一維各呼叫一次。remaining 自 48 倒數到 0，使用移位、比較與條件減法。")
    c.box(482,129,369,57,"IDLE 等待 start",size=16)
    c.box(554,218,225,92,"start？","decision")
    c.arrow((666,186),(666,218))
    c.arrow((554,264),(402,264),(402,156),(482,156),label="否")
    c.box(467,348,399,71,"remaining ← 48；remainder ← 0\nbits ← |numerator|；鎖存 divisor 與符號","action",16)
    c.arrow((666,310),(666,348),label="是",at=(691,327))
    c.box(467,466,399,94,"ITERATE\ntrial ← {remainder, bits[47]}\ntake ← trial ≥ divisor",size=16)
    c.arrow((666,419),(666,466))
    c.box(439,593,455,67,"remainder ← take ? trial − divisor : trial\nbits ← {bits[46:0], take}；remaining 減 1","action",15)
    c.arrow((666,560),(666,593))
    c.box(536,692,260,89,"remaining 原值 == 1？","decision",15)
    c.arrow((666,660),(666,692))
    c.arrow((536,736),(307,736),(307,512),(467,512),label="否：再做一位",at=(413,718))
    c.box(949,706,345,61,"quotient ← 帶符號的 next_bits\nready ← 1（單拍）","action",15)
    c.arrow((796,736),(949,736),label="是")
    c.arrow((1121,706),(1121,156),(851,156),label="回 IDLE",at=(1052,142))
    c.text(44,863,"DIV_START 送 start。DIV_WAIT 等待 ready，收到後把 quotient 寫到 attention activation。",16,left=True,color=SECOND)
    c.save()


if __name__ == "__main__":
    for build in (system_fsm, micro_fsm, datapath, interface, asmd_gemv, asmd_emit, asmd_divider):
        build()
