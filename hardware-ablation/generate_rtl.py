"""Generate independent lossless attention variants from checked RTL anchors."""
from pathlib import Path
import shutil
from build_kv_schedule import ROOT, replace


def shorten(text):
    # abs(sum(w*v)) <= 2**23 * sum(w), so the first 24 quotient bits vanish.
    text = replace(text, "    logic [5:0] remaining;", """    // Signed 24-bit values and nonnegative weights bound |quotient| by 2^23.
    // Initialize at the exact state after the first 24 zero quotient bits.
    wire [47:0] magnitude = numerator < 0 ? -numerator : numerator;
    logic [5:0] remaining;""")
    text = replace(text, "remaining <= 24;", "remaining <= 12;")
    text = replace(text, "bits <= numerator < 0 ? -numerator : numerator;", "bits <= {magnitude[23:0], 24'b0};")
    return replace(text, "remainder <= 0;", "remainder <= magnitude[45:24];")


def generate(base, name, action):
    for label in (base, name):
        if not label.isidentifier() or not label.isascii():
            raise ValueError(label)
    src, dest = ROOT/base, ROOT/name
    target, transform = TRANSFORMS[action]
    path = Path("rtl")/target
    rtl = transform((src/path).read_text())
    dest.mkdir()
    for folder in ("rtl", "inference_rom"):
        shutil.copytree(src/folder, dest/folder)
    for ext in ("qpf","qsf","sdc"):
        shutil.copy2(src/f"tinygpt_de1.{ext}",dest)
    (dest/path).write_text(rtl,encoding="ascii")


TRANSFORMS = {"div12": ("attention_divider.sv", shorten)}

def parallel_v(text, lanes):
    """Generate striped synchronous banks with masked last-group probabilities."""
    if lanes not in (2,4):
        raise ValueError(lanes)
    shift = lanes.bit_length()-1
    def each(line):
        return "\n".join(line.replace("@",str(i)) for i in range(lanes))
    text = replace(text, '    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] v_cache [0:2047];',
        each(f'    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] v_bank_@ [0:{2048//lanes-1}];'))
    text = replace(text, ", v_word;", ";\n"+each("""    logic signed [23:0] v_word_@;
    logic [15:0] v_weight_@;
    logic v_valid_@;"""))
    text = replace(text,"    wire next_v_key = state == V_ADD && key_position != last_position;",
        f"""    // Advance by one bank group. K addresses continue to count individual keys.
    wire v_last = key_position[5:{shift}] == last_position[5:{shift}];
    wire [{5-shift}:0] v_group = key_position[5:{shift}] + (state == V_ADD && !v_last);""")
    text = replace(text, "6'(next_k_key || next_v_key)", "6'(next_k_key)")
    text = replace(text, "wire [10:0] v_address = {read_key, head, read_lane};",
                   f"wire [{10-shift}:0] v_address = {{v_group, head, read_lane}};")
    products = each("    wire signed [47:0] v_mul_@ = !v_valid_@ ? 48'sd0 : v_word_@ * $signed({1'b0, v_weight_@});")
    # Carry-save tree followed by a single 48-bit carry propagation.
    terms = ["attention_sum"] + [f"v_mul_{i}" for i in range(lanes)]
    for j in range(lanes-1):
        a,b,c,*terms = terms
        products += f"""
    wire [47:0] v_s{j} = {a} ^ {b} ^ {c};
    wire [47:0] v_c{j} = (({a} & {b}) | ({a} & {c}) | ({b} & {c})) << 1;"""
        terms.extend([f"v_s{j}",f"v_c{j}"])
    text = replace(text, "    wire signed [47:0] v_product = v_word * $signed({1'b0, probability[key_position]});", products)
    reads = each(f"""            v_word_@ <= v_bank_@[v_address];
            v_valid_@ <= {{v_group, {shift}'d@}} <= last_position;
            v_weight_@ <= probability[{{v_group, {shift}'d@}}];""")
    text = replace(text, """        if (state == V_FETCH || state == V_ADD)
            v_word <= v_cache[v_address];""", """        if (state == V_FETCH || state == V_ADD) begin
"""+reads+"\n        end")
    writes = each(f"                {shift}'d@: v_bank_@[{{position[5:{shift}], store_row[4:0]}}] <= linear_value[23:0];")
    text = replace(text,"""            if (store_row[6])
                v_cache[{position, store_row[4:0]}] <= linear_value[23:0];""",
        f"""            if (store_row[6]) begin
                case (position[{shift-1}:0])
{writes}
                endcase
            end""")
    text = replace(text, """                    attention_sum <= attention_sum + v_product;
                    if (key_position == last_position)""",
        f"""                    attention_sum <= {terms[0]} + {terms[1]};
                    if (v_last)""")
    return replace(text, """                        key_position <= key_position + 1'b1;
                        state <= V_ADD;""",f"""                        key_position <= key_position + 6'd{lanes};
                        state <= V_ADD;""")


for width in (2,4):
    TRANSFORMS[f"v{width}"] = ("tinygpt_core.sv", lambda t, w=width: parallel_v(t,w))


def wider_qk(text):
    """Four K banks per head, each reading a distinct dimension."""
    text = replace(text, """    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] k_even [0:1023];
    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] k_odd [0:1023];""",
        "\n".join(f'    (* ramstyle = "M10K, no_rw_check" *) logic signed [23:0] k_bank_{i} [0:511];' for i in range(4)))
    text = replace(text,"k_even_word, k_odd_word","k_word_0, k_word_1, k_word_2, k_word_3")
    for old,new in [("lane_index != 14","lane_index != 12"),("lane_index == 14 &&","lane_index == 12 &&"),
                    ("if (lane_index == 14)","if (lane_index == 12)"),
                    ("lane_index[3:0] + 4'd2","lane_index[3:0] + 4'd4"),
                    ("lane_index + 5'd2","lane_index + 5'd4"),
                    ("[9:0] k_address = {read_key, head, read_lane[3:1]}",
                     "[8:0] k_address = {read_key, head, read_lane[3:2]}")]:
        text = replace(text,old,new)
    start = text.index("    wire signed [47:0] qk_even")
    end = text.index("    wire signed [31:0] score =",start)
    products = "\n".join(f"    wire signed [47:0] qk_{i} = $signed(query[{{head, lane_index[3:2], 2'd{i}}}][23:0]) * k_word_{i};" for i in range(4))
    text = text[:start]+products+"""
    // Keep the feedback path to a single carry propagation.
    wire [47:0] ks0 = qk_0 ^ qk_1 ^ qk_2;
    wire [47:0] kc0 = ((qk_0 & qk_1) | (qk_0 & qk_2) | (qk_1 & qk_2)) << 1;
    wire [47:0] ks1 = ks0 ^ kc0 ^ qk_3;
    wire [47:0] kc1 = ((ks0 & kc0) | (ks0 & qk_3) | (kc0 & qk_3)) << 1;
    wire [47:0] ks2 = ks1 ^ kc1 ^ attention_sum;
    wire [47:0] kc2 = ((ks1 & kc1) | (ks1 & attention_sum) | (kc1 & attention_sum)) << 1;
    wire signed [47:0] next_dot = ks2 + kc2;
"""+text[end:]
    text = replace(text,"""            k_even_word <= k_even[k_address];
            k_odd_word <= k_odd[k_address];""",
        "\n".join(f"            k_word_{i} <= k_bank_{i}[k_address];" for i in range(4)))
    return replace(text,"""            else if (store_row[0])
                k_odd[{position, store_row[4:1]}] <= linear_value[23:0];
            else
                k_even[{position, store_row[4:1]}] <= linear_value[23:0];""",
        "            else begin\n                case (store_row[1:0])\n"+
        "\n".join(f"                    2'd{i}: k_bank_{i}[{{position, store_row[4:2]}}] <= linear_value[23:0];" for i in range(4))+
        "\n                endcase\n            end")


TRANSFORMS["qk4"] = ("tinygpt_core.sv", wider_qk)
