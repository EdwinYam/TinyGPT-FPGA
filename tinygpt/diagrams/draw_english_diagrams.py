from pathlib import Path
import textwrap

import draw_control_diagrams as base
from draw_control_diagrams import Chart, ACCENT, SECOND

base.OUT = Path(__file__).resolve().parent / "en"
base.OUT.mkdir(exist_ok=True)


def table(c, y, names, widths, rows, font=16):
    x0 = 44
    height = 39
    x = x0
    for name, width in zip(names, widths):
        c.box(x, y, width, height, name, size=15)
        x += width
    y += height
    for row in rows:
        lines = [textwrap.fill(t, max(12, int(w/(font * 0.54))-3),
                               break_long_words=False, break_on_hyphens=False)
                 for t, w in zip(row, widths)]
        height = max(48, 17 + max(t.count("\n")+1 for t in lines) * (font+5))
        x = x0
        for index, (t,w) in enumerate(zip(lines, widths)):
            c.box(x, y, w, height, kind="panel" if index == 0 else "terminal")
            c.text(x+12, y+height/2, t, font, bold=index==0, left=True)
            x += w
        y += height
    return y


def note(c, x, y, text):
    c.text(x,y,text,16,left=True,color=SECOND)


def core_page(file, title, subtitle, states, rows, foot, height):
    height += 111
    c = Chart(file, 1510, height, title, subtitle)
    span = 1420
    step = span / len(states)
    for i, label in enumerate(states):
        x = round(44 + step*i)
        c.box(x,139,round(step)-29,60,label,size=15)
        if i > 0:
            c.arrow((x-29,169),(x,169))
    feedback = {
        "v1_02_core_input_embedding_ln": ((3,1,"more features"), (9,7,"more features")),
        "v1_03_core_gemv": ((3,2,"more tiles"), (5,2,"more rows")),
        "v1_04_core_attention": ((1,0,"next lane / key"), (3,2,"next key"),
                                 (5,4,"next key"), (7,4,"next V lane"), (7,0,"next head")),
        "v1_05_core_output": ((1,0,"more GELU features"),),
    }
    center = lambda i: round(44 + step*i) + (round(step)-29)//2
    for level,(origin,dest,label) in enumerate(feedback[file]):
        low = 223 + 22*level
        # Stagger overlapping vertical segments so distinct guards remain visible.
        left,right = center(dest)-level*4,center(origin)+level*4
        c.arrow((right,199),(right,low),(left,low),(left,199),
                label=label,at=((left+right)/2,low-10))
    y = table(c,346,("RTL state", "Moore-style state action", "Next state and conditional edge actions"),
              (185,491,744),rows)
    for i,t in enumerate(foot):
        note(c,44,y+30+24*i,t)
    assert y+40+24*max(0,len(foot)-1) <= height, (file,y,height)
    c.save()


def overview():
    c=Chart("v1_01_system_moore",1480,790,"V1.1  System controller — Moore view",
            "Observable UI modes come from the registered busy, done and paused flags. Key events are transition inputs.")
    nodes=((55,"INPUT\nLED9:8 = 00\nInput preview"),(417,"INFER\nLED9:8 = 01\nInput preview"),
           (779,"SCROLL\nLED9:8 = 10\nSix-character window"),(1141,"PAUSED\nLED9:8 = 11\nHold window"))
    for x,t in nodes:
        c.box(x,151,273,108,t)
    c.arrow((328,204),(417,204),label="start",at=(373,187))
    c.arrow((690,204),(779,204),label="done",at=(734,187))
    c.arrow((1052,189),(1141,189),label="pause",at=(1096,171))
    c.arrow((1141,227),(1052,227),label="resume",at=(1096,246))
    c.arrow((105,259),(105,295),(272,295),(272,259),label="append a valid ASCII byte",at=(188,317))
    note(c,450,305,"Reset returns every mode to INPUT. Start requires a nonempty prompt.")
    c.text(55,370,"Inference supervisor — macro-state view",22,left=True,bold=True,color=ACCENT)
    steps=(("IDLE","Capture input"),("PREFILL","Embedding / LN / QKV"),
           ("ATTEND","Cached K and V"),("PROJECT","Projection / FFN / head"),("EMIT","Publish next byte"))
    for i,(a,b) in enumerate(steps):
        x=55+281*i
        c.box(x,409,234,75,f"{a}\n{b}",size=16)
        if i: c.arrow((x-47,447),(x,447))
    c.arrow((1280,484),(1280,555),(453,555),(453,484),label="output count < 24: append byte to context, run one new position",at=(866,536))
    c.arrow((1340,484),(1340,633),(172,633),(172,484),label="24th byte: set done and clear busy",at=(755,615))
    note(c,55,701,"PREFILL initially scans the whole prompt. Later iterations reuse the KV cache and compute only the new position.")
    note(c,55,735,"The core has 27 actual RTL states; the named macro-states on this page summarize their roles.")
    c.save()


def core():
    core_page("v1_02_core_input_embedding_ln","V1.2  Core FSM — Input, embedding and LayerNorm",
        "One core state register serves all the V1.2–V1.5 panels. State actions and input-dependent edge actions are shown separately.",
        ("IDLE","EMB_TOKEN","EMB_POS","EMB_SAVE","N_SUM","N_VAR","N_INDEX","N_WAIT","N_MUL","N_WRITE"),[
        ("IDLE","Poll append and start. After completion, remain locked until reset.",
         "Valid append / write token and increment prompt length → IDLE. Else valid start / latch model, initialize counters, set busy → EMB_TOKEN. Otherwise → IDLE."),
        ("EMB_TOKEN","Read token embedding at the current feature index.","Unconditional → EMB_POS."),
        ("EMB_POS","Capture token word; read position embedding.","Unconditional → EMB_SAVE."),
        ("EMB_SAVE","Store token word + position word in hidden[index].",
         "index = 31 / set norm_stage = 0 and clear sum, index → N_SUM. Otherwise / index++ → EMB_TOKEN."),
        ("N_SUM","Accumulate the 32 hidden values.","index = 31 / capture mean, clear variance sum and index → N_VAR. Otherwise / index++ → N_SUM."),
        ("N_VAR","Accumulate squared differences from mean.","index = 31 / index = 0 → N_INDEX. Otherwise / index++ → N_VAR."),
        ("N_INDEX","Register variance-derived inverse-square-root LUT address.","Unconditional → N_WAIT."),
        ("N_WAIT","Wait for registered inverse and normalization parameters.","Unconditional → N_MUL."),
        ("N_MUL","Compute centered value × inverse standard deviation.","Unconditional → N_WRITE."),
        ("N_WRITE","Apply learned gamma/beta; write one output to act.",
         "index = 31 / choose QKV, UP or LOGITS from norm_stage; clear index and maximum → Q_SCAN. Otherwise / index++ → N_WAIT."),
        ],("The synchronous reset has priority over all normal transitions and returns the core to IDLE.",),1130)

    core_page("v1_03_core_gemv","V1.3  Core FSM — Quantize, schedule and write a GEMV row",
        "Moore read/send control with synchronous Mealy-style guarded updates. The separate MAC is shown in V1.6.",
        ("Q_SCAN","Q_PACK","G_FETCH","G_SEND","G_SCALE","G_STORE"),[
        ("Q_SCAN","Compare |activation| with the running maximum.",
         "Final input / compute shift, clear index and pack_word → Q_PACK. Otherwise / index++ → Q_SCAN."),
        ("Q_PACK","Round and clamp one activation; shift it into pack_word.",
         "Every 16th value / write one 128-bit tile. Final input / clear row and tile, initialize best and best_score → G_FETCH. Otherwise / index++ → Q_PACK."),
        ("G_FETCH","Allow packed weights and row coefficients to register.","Unconditional → G_SEND."),
        ("G_SEND","tile_valid = 1. first_tile and last_tile come from tile index.",
         "Last tile → G_SCALE. Otherwise / tile++ → G_FETCH."),
        ("G_SCALE","Wait for the MAC row_valid pulse.",
         "row_valid / register row_sum × row scale → G_STORE. Otherwise → G_SCALE."),
        ("G_STORE","Requantize, add bias and route result by stage.",
         "More rows / row++, tile=0 → G_FETCH. On last row, use the stage exit table below."),
        ],(
        "QKV with more prefix positions → EMB_TOKEN; QKV at the final position → K_FETCH; PROJECT → N_SUM (norm_stage=1).",
        "UP → GELU_FETCH; DOWN → N_SUM (norm_stage=2); LOGITS → EMIT. All five operations reuse one GEMV engine.",
        ),890)

    core_page("v1_04_core_attention","V1.4  Core FSM — Causal attention",
        "For each head, scan cached K to compute scores, build the exponential weights, then normalize weighted V.",
        ("K_FETCH","K_ADD","E_FETCH","E_SAVE","V_FETCH","V_ADD","DIV_START","DIV_WAIT"),[
        ("K_FETCH","Request one K cache word.","Unconditional → K_ADD."),
        ("K_ADD","Multiply the query feature by its K feature and accumulate.",
         "More features / increment lane → K_FETCH. End of dot product / store score and max, clear lane and sum; advance position → K_FETCH, or finish positions → E_FETCH."),
        ("E_FETCH","Fetch exp LUT using the difference from maximum score.","Unconditional → E_SAVE."),
        ("E_SAVE","Store the weight and accumulate the denominator.",
         "More positions / position++ → E_FETCH. Last position / clear position and V sum → V_FETCH."),
        ("V_FETCH","Request one V cache word.","Unconditional → V_ADD."),
        ("V_ADD","Accumulate probability × V for the current feature.",
         "More positions / position++ → V_FETCH. Last position → DIV_START."),
        ("DIV_START","Assert divider start for one clock.","Unconditional → DIV_WAIT."),
        ("DIV_WAIT","Wait for divider ready.",
         "ready / store quotient and clear position and sum. More features → V_FETCH; more heads → K_FETCH; both heads complete → Q_SCAN with stage=PROJECT. Otherwise → DIV_WAIT."),
        ],("K/V scans run from position 0 through the current position. The core never reads future context.",),1030)

    core_page("v1_05_core_output","V1.5  Core FSM — GELU, argmax and autoregressive output",
        "The FFN and LM head run through the same LayerNorm and GEMV panels. The chart below expands their exit states.",
        ("GELU_FETCH","GELU_SAVE","GEMV + final LN","EMIT"),[
        ("GELU_FETCH","Read GELU LUT for one signed activation.",
         "Unconditional → GELU_SAVE."),
        ("GELU_SAVE","Write LUT result, zero below -8 or retain the input above +8.",
         "More features / index++ → GELU_FETCH. Last of 128 / set stage=DOWN and clear index/maximum → Q_SCAN."),
        ("G_STORE: LOGITS","Compare each output logit against best_score.",
         "If strictly greater / save score and ASCII index. On a tie, retain the earlier index. Final row → EMIT."),
        ("EMIT","Set char_valid, register best as output_char and increment emitted.",
         "emitted = 23 / clear busy, set done → IDLE. Otherwise / write best to the next token slot and advance position → EMB_TOKEN."),
        ],(
        "The G_STORE row is a named GEMV state with stage=LOGITS. The GEMV box at the top summarizes its full subgraph.",
        "The board captures the registered char_valid pulse into story[received]. The display shows only the generated suffix.",
        ),715)


def peripheral():
    c=Chart("v1_06_mac_divider_capture",1510,1050,"V1.6  MAC, divider and result capture controllers",
            "Mealy means an edge action depends on an input; Moore means a visible output is determined by the current registered state.")
    c.text(44,133,"A. gemv_mac16 — one-state registered Mealy controller",21,bold=True,left=True,color=ACCENT)
    c.box(52,169,296,68,"ACCEPT / HOLD",size=18)
    c.arrow((348,190),(533,190),(533,222),(348,222),label="tile_valid / update acc; last_tile / publish row",at=(667,164))
    note(c,574,215,"Invalid tile: hold acc and row data, clear row_valid. Reset: clear all three registers.")
    note(c,52,277,"The core schedules first and last tiles. The MAC has no separate row-state register.")
    c.text(44,337,"B. attention_divider — Moore interface with a registered READY state",21,bold=True,left=True,color=ACCENT)
    for x,t in ((52,"IDLE\nready=0"),(496,"ITERATE\nready=0"),(990,"READY\nready=1")):
        c.box(x,378,270,74,t)
    c.arrow((322,414),(496,414),label="start / load operands",at=(409,395))
    c.arrow((766,414),(990,414),label="remaining=1 / save quotient",at=(878,395))
    c.arrow((576,452),(576,505),(686,505),(686,452),label="remaining>1 / shift & subtract",at=(632,529))
    c.arrow((1125,452),(1125,576),(187,576),(187,452),label="next clock without start",at=(656,561))
    note(c,52,615,"RTL encodes ITERATE with remaining>0 and READY with the ready bit. start has priority and can reload operands.")
    c.text(44,674,"C. Result capture / cycle count — guarded register controller",21,bold=True,left=True,color=ACCENT)
    y=table(c,712,("Current mode","Condition","Synchronous action"),
      (250,410,760),[
        ("COLLECT","char_valid && received < 24","Write one ASCII byte at story[received]; increment received."),
        ("COUNT","busy","Increment busy_cycles while inference runs. This operation can overlap COLLECT."),
        ("CLEAR","reset","Clear story, received and busy_cycles. The reset branch has priority."),
      ])
    note(c,44,y+25,"COLLECT and COUNT describe simultaneous enables in the board wrapper, not extra encoded states.")
    c.save()


def ui():
    c=Chart("v1_07_keys_marquee",1510,1055,"V1.7  Push-button and marquee FSMs",
            "Both controllers run on CLOCK_50. Slow operations use clock enables.")
    c.text(44,139,"A. KEY0 / KEY1 / KEY2 — Moore debouncer with a registered press pulse",21,bold=True,left=True,color=ACCENT)
    for x,t in ((55,"RELEASED\npulse=0"),(562,"PRESS_PULSE\npulse=1"),(1069,"HELD\npulse=0")):
        c.box(x,178,281,74,t)
    c.arrow((336,215),(562,215),label="low stable for 5 ms",at=(449,195))
    c.arrow((843,215),(1069,215),label="next clock",at=(956,195))
    c.arrow((1200,252),(1200,315),(195,315),(195,252),label="high stable for 5 ms",at=(693,300))
    note(c,55,358,"A two-flop synchronizer feeds the stability counter. A mismatch must persist for 250,000 clock ticks.")
    note(c,55,386,"The pulse is decoded from debounced level and its previous sample. KEY3 uses a synchronized active-low reset level.")
    c.text(44,445,"B. story_marquee — Moore mode view with guarded timer actions",21,bold=True,left=True,color=ACCENT)
    for x,t in ((55,"PREVIEW\npause=0, offset=0"),(562,"SCROLL\nshow current window"),(1069,"PAUSED\nhold current window")):
        c.box(x,484,281,74,t)
    c.arrow((336,522),(562,522),label="done=1",at=(449,503))
    c.arrow((843,509),(1069,509),label="pause pulse",at=(956,491))
    c.arrow((1069,542),(843,542),label="pause pulse",at=(956,562))
    c.arrow((622,558),(622,611),(786,611),(786,558),label="tick / offset = (offset + 1) mod (P + 30)",at=(704,635))
    y=table(c,681,("Priority","Guard","Register action"),
        (250,410,760),[
        ("1. Clear","reset || !done","timer=0; offset=0; paused=0. Return to preview."),
        ("2. Toggle","toggle_pause","Invert paused. Preserve timer and offset."),
        ("3. Scroll tick","!paused && timer = 19,999,999","Clear timer and advance offset modulo P + 30 (P = prompt length)."),
        ("4. Count / hold","!paused / paused","Increment timer when scrolling. Hold all display registers when paused."),
    ])
    note(c,44,y+25,"Frame selection and ASCII/hex decoders are combinational and have no FSM of their own.")
    c.save()


def components(file,title,subtitle,labels,rows,foot,height=895):
    c=Chart(file,1510,height,title,subtitle)
    step=1420/len(labels)
    for i,(text,kind) in enumerate(labels):
        x=44+round(i*step)
        c.box(x,146,round(step)-29,74,text,kind,size=16)
        if i:
            c.arrow((x-29,183),(x,183))
    y=table(c,261,("Small circuit","What it does","Concrete detail"),
            (270,565,585),rows)
    for i,t in enumerate(foot):
        note(c,44,y+34+i*25,t)
    assert y+46+25*max(len(foot)-1,0) <= height,(file,y,height)
    c.save()


def v2():
    components("v2_01_quantize_and_address","V2.1  Prepare activations and fetch weights",
      "Before a MAC cycle, the controller converts one input vector to INT8 and reads the matching tile from the selected model ROM.",
      (("Absolute value +\nrunning maximum","state"),("Highest-set-bit\npriority encoder","state"),
       ("Round / shift /\nclamp to INT8","mux"),("Pack 16 bytes\ninto one tile","state"),("Select tile and\nread weight ROM","mux")),
      [
      ("Absolute-value circuit","Turn each signed activation into a nonnegative magnitude.","Its sign selects x or -x. Only magnitudes are used to choose the scale."),
      ("Comparator + max register","Replace the running maximum if the new magnitude is larger.","A comparator controls a hold-or-replace MUX. Q_SCAN examines all 32 or 128 inputs."),
      ("Priority encoder","Encode the position of the most significant set bit in the maximum.","max_abs=1000 has highest bit 9. The RTL chooses shift=max(0,9-6)=3."),
      ("Shifter + clamp","Round and arithmetic-shift the signed activation; saturate to [-127,127].","With shift=3, x=-17 becomes (-17+4) >>> 3 = -2. Clamp prevents wraparound."),
      ("Pack register + tile MUX","Collect sixteen 8-bit values into one 128-bit word; select one tile for the MAC.","Q_PACK pushes one byte per clock. Byte 0 occupies bits [7:0]. The tile index selects the complete word."),
      ("Decoder + address adder","Use stage, output row and tile index to select the weight ROM address.","Address = base + row × tiles_per_row + tile. For 2 or 8 tiles, the row multiply is a shift."),
      ("ROM bank select","Prepend the model profile bit to the weight and coefficient addresses.","SW[9] is latched at start, so changing it mid-inference cannot change the active bank."),
      ],("Q_SCAN and Q_PACK are controller states. The individual circuits above implement their calculations.",),1030)

    components("v2_02_lane_and_adder_tree","V2.2  Inside a 16-lane dot product",
      "A tile is sixteen weight bytes paired with sixteen activation bytes. Each product and tree stage keeps its sign.",
      (("Extract lane bytes\nfrom both tiles","state"),("16 signed\n8 × 8 multipliers","state"),
       ("16 mask MUXes\nproduct or 0","mux"),("Four levels of\npairwise addition","state"),("20-bit tile sum\n→ 32-bit extension","state")),
      [
      ("Byte slicers","Take the weight and activation for the same lane.","Lane k reads bits [8k+7:8k] from each tile. This is fixed wiring."),
      ("Signed multiplier","Multiply one signed 8-bit weight with one signed 8-bit activation.","Weight -2 and activation 3 produce a signed 16-bit result -6."),
      ("Mask MUX","Pass the product when the lane is enabled, else pass zero.","Useful for partial tiles. All 16 lanes are enabled in the deployed TinyGPT matrices."),
      ("Balanced adder tree","Sum all sixteen products in four pairwise levels, reducing the number of signals at each level.",
       "16×16-bit products → 8×17-bit sums → 4×18-bit → 2×19-bit → 1×20-bit sum."),
      ("Sign-extension wires","Copy the final sign bit into the upper twelve bits before the 32-bit row adder.",
       "The signed 20-bit value -4 is still -4 in 32 bits. A zero-fill would change a negative sum."),
      ],(
      "Example tile: (-2 × 3) + (4 × -2) + (masked lane) + (5 × 2) = -6 - 8 + 0 + 10 = -4.",
      "The remaining lanes in the example contribute zero. The adder tree is combinational in the current RTL.",
      ),846)

    components("v2_03_accumulate_and_rescale","V2.3  Accumulate a row, apply its scale and add bias",
      "A row can span multiple tiles. The MAC publishes a row result only on the last valid tile.",
      (("INT32 tile_sum\n+ previous acc","state"),("first_tile MUX\nnew sum or add","mux"),
       ("Accumulator and\nrow output register","state"),("Row scale\nmultiplier + shift","state"),
       ("Signed bias\nadder","state")),
      [
      ("INT32 adder","Add the current tile contribution to the previous accumulator value.",
       "After tile 0 gives -4, tile 1 contributing +9 produces the row sum +5."),
      ("First-tile MUX","Choose the current tile sum on the first tile; otherwise choose the adder result.",
       "Starting a new row discards the previous row's accumulator without an extra clear cycle."),
      ("Accumulator register","Capture next_sum whenever tile_valid is high.","A bubble holds the accumulator. Reset clears it."),
      ("Row register + valid FF","Capture next_sum when tile_valid && last_tile. Register that condition as row_valid.",
       "The row data stays available after the pulse. The controller moves from G_SCALE to G_STORE."),
      ("Scale multiplier + shifter","Multiply by the row's fixed-point weight scale; round and shift by 20-activation_shift.",
       "For row_sum=5, stored scale=262144 (=0.25 in Q20), and activation_shift=3, the shifted result is 10."),
      ("Bias adder","Add that output row's signed bias in the common Q10 activation units.",
       "A bias of -2 integer Q10 units changes the example from 10 to 8 (8/1024 in real units)."),
      ],("The scale multiplier result is registered before shift and bias. This separates the arithmetic across two core states.",),929)

    components("v2_04_route_and_argmax","V2.4  Route a completed row and choose the output byte",
      "The stage decoder and write enables let one physical datapath implement QKV, both FFN projections and the LM head.",
      (("Completed\nlinear_value","state"),("Stage decoder\n+ write DEMUX","mux"),
       ("Destination\nregister / RAM","state"),("LM-head compare\n& best registers","state"),("ASCII byte\non EMIT","terminal")),
      [
      ("Stage decoder","Translate the current stage to matrix base, row count and tiles per row.",
       "QKV has 96 rows. FFN up and LM head have 128. Projection and FFN down have 32."),
      ("Destination demultiplexer","Assert only the destination write enable for the current row and stage.",
       "QKV: rows 0–31 go to Q, 32–63 to K and 64–95 to V. K and V are stored in on-chip cache."),
      ("Residual adder","Add the projection result to the previous hidden value when the stage is PROJECT or DOWN.",
       "This keeps the skip connection. For UP, store the result in act so GELU can read it."),
      ("Argmax comparator","In LOGITS, compare the current signed logit with the stored maximum.",
       "A greater logit replaces both best_score and best (the row's ASCII ID). A tie keeps the earlier row."),
      ("Result write enable","EMIT registers best and pulses char_valid. The board writes one byte into the story register.",
       "The first 23 bytes also feed the next token slot. The 24th sets done and ends inference."),
      ],("The RTL uses per-destination write enables and indexed memories. DEMUX describes the equivalent hardware behavior.",),863)

    components("v2_05_keyboard_display","V2.5  Build the keypad and display from simple circuits",
      "This is a separate datapath. The inference controller supplies only the output byte, its valid pulse and the mode flags.",
      (("Switches and\nactive-low keys","state"),("Synchronize,\ndebounce, pulse","state"),
       ("Store prompt /\nstore result bytes","state"),("Byte MUXes and\n7-seg decoders","mux"),
       ("Preview / story\nframe MUX → HEX","mux")),
      [
      ("Synchronizer + counter","Two flip-flops sample key levels. A counter requires 5 ms of stability for KEY0–KEY2.",
       "A rising press event is detected from the new debounced level and its previous value."),
      ("Prompt register write","A valid KEY0 event decodes the current prompt count as the write address.",
       "The lower seven switch bits form the ASCII byte. The prompt has at most 16 bytes; a copy feeds the marquee."),
      ("Result register write","The received counter selects the next of twenty-four byte slots.","A new output byte is written only when char_valid is asserted."),
      ("Offset counter + six byte MUXes","Compute six consecutive positions with wrap modulo P + 30.",
       "Positions 0…P-1 show the prompt, P…P+23 the result, P+24…P+29 a space."),
      ("ASCII and hex decoders","Produce the seven active-low segment signals for one character or hex digit.",
       "In preview, HEX5 shows the glyph, HEX3:2 the prompt length and HEX1:0 the switch byte."),
      ("Frame MUX","Select the whole preview frame when done=0 and the six-character window when done=1.",
       "The paused bit freezes the window counter. The segment decoders continue showing the same frame."),
      ],("SW[9] selects the model. LED9 indicates done; LED8 means busy before completion and paused after completion.",),927)


def asmd():
    c=Chart("v3_01_gemv_asmd",1420,1120,"V3  GEMV scheduler — ASMD",
            "Rectangles are states, diamonds are tests, and green rounded boxes are conditional register transfers on that clock edge.")
    c.box(516,135,388,50,"Entry from Q_PACK: row=0, tile=0","terminal",16)
    c.box(516,211,388,63,"G_FETCH\nRegister ROM tile and row coefficients",size=16)
    c.arrow((710,185),(710,211))
    c.box(516,308,388,66,"G_SEND\nAssert tile_valid; update MAC",size=16)
    c.arrow((710,274),(710,308))
    c.box(586,405,248,82,"Last tile?","decision")
    c.arrow((710,374),(710,405))
    c.box(159,421,248,51,"tile ← tile + 1","action")
    c.arrow((586,446),(407,446),label="no")
    c.arrow((159,446),(105,446),(105,244),(516,244))
    c.box(516,525,388,59,"G_SCALE\nWait for registered row_valid",size=16)
    c.arrow((710,487),(710,525),label="yes",at=(735,506))
    c.box(586,617,248,82,"row_valid?","decision")
    c.arrow((710,584),(710,617))
    c.arrow((834,658),(1071,658),(1071,555),(904,555),label="no / wait",at=(952,641))
    c.box(477,729,466,54,"scaled_sum ← row_sum × weight_scale","action",16)
    c.arrow((710,699),(710,729),label="yes",at=(735,713))
    c.box(516,814,388,70,"G_STORE\nRound, shift, add bias and route result",size=16)
    c.arrow((710,783),(710,814))
    c.box(586,913,248,87,"Last row?","decision")
    c.arrow((710,884),(710,913))
    c.box(145,930,260,52,"row ← row + 1; tile ← 0","action",15)
    c.arrow((586,956),(405,956),label="no")
    c.arrow((145,956),(62,956),(62,228),(516,228))
    c.box(1010,929,343,53,"Dispatch by stage (see V1.3)","terminal",15)
    c.arrow((834,956),(1010,956),label="yes")
    note(c,44,1064,"Read the state box, then all its attached decisions and transfers before crossing into the next state.")
    c.save()


def adder_tree():
    c=Chart("v2_06_lane_schematic",1510,910,"V2.6  Schematic detail — byte slices, lane mask and tree",
            "The top shows one lane. The bottom traces four example lanes through the first two adder levels.")
    c.box(55,140,260,60,"weight_tile[8k +: 8]")
    c.box(55,226,260,60,"activation_tile[8k +: 8]")
    c.box(386,179,180,70,"Signed 8 × 8\nmultiplier")
    c.arrow((315,170),(350,170),(350,196),(386,196))
    c.arrow((315,256),(350,256),(350,231),(386,231))
    c.box(658,159,152,110,"2:1 MUX","mux")
    c.arrow((566,210),(614,210),(614,193),(658,193),label="16-bit product",at=(609,176))
    c.box(490,293,80,42,"0","terminal")
    c.arrow((570,314),(627,314),(627,240),(658,240))
    c.arrow((730,117),(730,173),label="lane_mask[k]",at=(792,134))
    c.box(917,181,238,60,"products[k] (signed 16)")
    c.arrow((810,211),(917,211))
    note(c,1168,194,"1 selects the product.")
    note(c,1168,227,"0 selects zero.")
    c.text(55,391,"Worked example: four nonzero or masked lanes",21,bold=True,left=True,color=ACCENT)
    for x,t in zip((55,303,551,799),("Lane 0\n-2 × 3 = -6","Lane 1\n4 × -2 = -8",
                               "Lane 2\nmasked → 0","Lane 3\n5 × 2 = 10")):
        c.box(x,431,207,70,t,size=16)
    for x,y in ((159,277),(407,277),(655,773),(903,773)):
        c.arrow((x,501),(x,535),(y,535),(y,567))
    c.box(161,567,232,63,"17-bit sum\n-6 + (-8) = -14",size=16)
    c.box(657,567,232,63,"17-bit sum\n0 + 10 = 10",size=16)
    c.arrow((277,630),(277,666),(525,666),(525,694))
    c.arrow((773,630),(773,666),(525,666),arrow=False)
    c.box(403,694,244,63,"18-bit sum\n-14 + 10 = -4",size=16)
    c.box(1066,694,347,63,"Other three 18-bit sums\nAll zero in this example","terminal",16)
    c.box(652,804,308,61,"19-bit pairs → 20-bit sum\nFull tile result = -4",size=16)
    c.arrow((525,757),(525,783),(763,783),(763,804))
    c.arrow((1240,757),(1240,783),(851,783),(851,804))
    c.save()


if __name__ == "__main__":
    overview()
    core()
    peripheral()
    ui()
    v2()
    adder_tree()
    asmd()

