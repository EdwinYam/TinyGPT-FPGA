"""Report Figures 1 and 3: top-level block diagram and core FSM phase summary.

Writes report_top_block.png and report_core_fsm.png next to this script.
Design values: prompt <= 16 characters, 24 generated characters.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
FONTS = Path("C:/Windows/Fonts")
INK, SECOND, EDGE, FILL = "#17304a", "#35506b", "#2f5d86", "#e9f2fb"
LOOP = "#9a5b13"
S = 2  # supersampling factor


def font(size, bold=False):
    return ImageFont.truetype(str(FONTS / ("arialbd.ttf" if bold else "arial.ttf")), S * size)


class Canvas:
    def __init__(self, w, h):
        self.im = Image.new("RGB", (S * w, S * h), "white")
        self.d = ImageDraw.Draw(self.im)

    def text(self, x, y, words, size, bold=False, color=INK, anchor="mm"):
        for i, line in enumerate(words.split("\n")):
            self.d.text((S * x, S * (y + i * (size + 4))), line, font=font(size, bold), fill=color, anchor=anchor)

    def box(self, x, y, w, h, title, sub, tsize=22, ssize=16):
        self.d.rounded_rectangle((S*x, S*y, S*(x+w), S*(y+h)), radius=S*12, fill=FILL, outline=EDGE, width=S*2)
        self.text(x + w/2, y + h*0.36, title, tsize, bold=True)
        self.text(x + w/2, y + h*0.72, sub, ssize, color=SECOND)

    def arrow(self, *pts, color=EDGE, label=None, at=None, lsize=15, lcolor=INK, head=True):
        self.d.line([(S*x, S*y) for x, y in pts], fill=color, width=S*3, joint="curve")
        if head:
            (px, py), (x, y) = pts[-2], pts[-1]
            if x == px:
                d = 1 if y > py else -1
                tri = [(x, y), (x-7, y-12*d), (x+7, y-12*d)]
            else:
                d = 1 if x > px else -1
                tri = [(x, y), (x-12*d, y-7), (x-12*d, y+7)]
            self.d.polygon([(S*a, S*b) for a, b in tri], fill=color)
        if label:
            self.text(*at, label, lsize, color=lcolor)

    def save(self, name):
        self.im.resize((self.im.width // S, self.im.height // S), Image.LANCZOS).save(OUT / name, optimize=True)


def top_block():
    c = Canvas(1500, 730)
    c.text(750, 44, "TinyGPT Storyteller on the DE1-SoC", 34, bold=True)
    W, H = 262, 96
    c.box(30, 172, W, H, "Switches and keys", "ASCII byte and controls")
    c.box(428, 172, W, H, "Board wrapper", "Synchronize and debounce")
    c.box(815, 172, W, H, "TinyGPT core", "Context, GEMV and attention")
    c.box(1206, 172, W, H, "Parameter ROMs", "Standard and creative banks")
    c.box(428, 367, W, H, "JTAG test interface", "Source/probe commands")
    c.box(30, 563, W, H, "HEX and LEDs", "Preview, output and status")
    c.box(428, 563, W, H, "Marquee", "Prompt + output window")
    c.box(815, 563, W, H, "Result register", "Capture 24 output bytes")

    c.arrow((292, 220), (428, 220), label="SW[9:0]\nKEY[3:0]", at=(359, 180))
    c.arrow((690, 220), (815, 220), label="append, start, reset\ninput_char, profile", at=(752, 148), lsize=14)
    c.arrow((898, 172), (898, 96), (578, 96), (578, 172), label="busy, done, prompt_length", at=(738, 78))
    c.arrow((1077, 211), (1206, 211), label="bank, address", at=(1143, 186), lsize=14)
    c.arrow((1206, 236), (1077, 236), label="weights, coefficients", at=(1143, 261), lsize=14)
    c.arrow((523, 367), (523, 268), label="jtag_command", at=(426, 321))
    c.arrow((592, 268), (592, 367), label="status, display_status", at=(700, 321))
    c.arrow((428, 244), (352, 244), (352, 513), (161, 513), (161, 563), label="input_frame, LEDR", at=(252, 485))
    c.arrow((690, 268), (748, 290), (748, 516), (612, 516), (612, 563),
            label="prompt_text, prompt_length\ntoggle_pause, reset", at=(842, 452), lsize=14)
    c.arrow((946, 268), (946, 563), label="output_char\nchar_valid", at=(1020, 383))
    c.arrow((815, 611), (690, 611), label="story[191:0]", at=(752, 584))
    c.arrow((428, 611), (292, 611), label="frame[41:0]", at=(359, 584))
    c.text(750, 702, "All modules use CLOCK_50. The wrapper selects the input preview or the marquee frame; "
                     "the marquee scrolls the prompt, then the 24 output bytes.", 15, color=SECOND)
    c.save("report_top_block.png")


def core_fsm():
    c = Canvas(1500, 710)
    c.text(44, 46, "TinyGPT core | FSM phase and transition summary", 32, bold=True, anchor="lm")
    W, H = 308, 104
    top = [("IDLE", "Accept nonempty start"), ("EMB / N states", "Embedding and first LayerNorm"),
           ("Q / G states", "Quantize and project Q/K/V"), ("K / E / V / DIV", "Two causal attention heads")]
    bottom = [("EMIT", "Publish byte and increment count"), ("LOGITS", "Final LayerNorm and argmax"),
              ("UP / GELU / DOWN", "Feed-forward and residual"), ("PROJECT", "Output projection and residual")]
    xs = [50, 414, 779, 1143]
    for x, (t, s) in zip(xs, top):
        c.box(x, 88, W, H, t, s)
    for x, (t, s) in zip(xs, bottom):
        c.box(x, 313, W, H, t, s)
    for a, b in zip(xs, xs[1:]):
        c.arrow((a + W, 140), (b, 140))
        c.arrow((b, 365), (a + W, 365))
    c.arrow((1297, 192), (1297, 313))
    c.arrow((945, 192), (945, 226), (630, 226), (630, 192), color=LOOP,
            label="more prompt positions", at=(795, 236), lcolor=LOOP, lsize=17)
    c.arrow((113, 313), (113, 192), color=LOOP, label="byte 24", at=(160, 273), lcolor=LOOP, lsize=17)
    c.arrow((319, 313), (319, 266), (519, 266), (519, 192), color=LOOP,
            label="bytes 1–23", at=(420, 280), lcolor=LOOP, lsize=17)
    c.text(44, 635, "QKV prefill repeats embedding for each prompt position (1–16). Attention begins at the last position.",
           19, color=SECOND, anchor="lm")
    c.text(44, 662, "EMIT returns to embedding with the new token until byte 24, then returns to IDLE and asserts done.",
           19, color=SECOND, anchor="lm")
    c.save("report_core_fsm.png")


if __name__ == "__main__":
    top_block()
    core_fsm()
