from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / 'TinyGPT-FPGA-upload'
BUILD = ROOT / 'build'
VARIANTS = ('baseline', 'gemv_prefetch', 'lanes32', 'divider2', 'attention_prefetch', 'mac_pipeline')


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Expected one occurrence of {old!r}')
    return text.replace(old, new)


def wide_mac(original, lanes):
    levels = lanes.bit_length() - 1
    original = original.replace('sixteen signed', f'{lanes} signed')
    original = original.replace('[15:0]  lane_mask', f'[{lanes-1}:0]  lane_mask')
    original = original.replace('[127:0]', f'[{8*lanes-1}:0]')
    begin = original.index('    wire signed [15:0] products')
    end = original.index('    // Start a new row')
    tree = [f'    wire signed [15:0] products [0:{lanes-1}];']
    for level in range(1, levels + 1):
        tree.append(f'    wire signed [{15+level}:0] sum_l{level} [0:{(lanes >> level)-1}];')
    tile = f'sum_l{levels}[0]'
    sign = f'{tile}[{15+levels}]'
    nodes = ', '.join(f'node{i}' for i in range(1, levels+1))
    tree += [
        '    logic signed [31:0] accumulator;',
        f"    wire signed [31:0] extended_tile = {{{{{16-levels}{{{sign}}}}}, {tile}}};",
        '    wire signed [31:0] next_sum;',
        '',
        f'    genvar lane, {nodes};',
        '    generate',
        f'        for (lane = 0; lane < {lanes}; lane++) begin : g_lane',
        '            assign products[lane] = lane_mask[lane]',
        '                ? $signed(weights[lane*8 +: 8]) * $signed(activation[lane*8 +: 8])',
        "                : 16'sd0;",
        '        end',
    ]
    for level in range(1, levels+1):
        prev = 'products' if level == 1 else f'sum_l{level-1}'
        node = f'node{level}'
        tree += [
            f'        for ({node} = 0; {node} < {lanes >> level}; {node}++) begin : g_level{level}',
            f'            assign sum_l{level}[{node}] = {prev}[2*{node}] + {prev}[2*{node}+1];',
            '        end',
        ]
    tree += ['    endgenerate', '']
    return original[:begin] + '\n'.join(tree) + original[end:]


def widen(core, mac, weight_path):
    core = core.replace('logic [127:0] activation_tiles [0:7]', 'logic [255:0] activation_tiles [0:3]')
    core = core.replace('logic [127:0] pack_word', 'logic [255:0] pack_word')
    core = core.replace('logic [127:0] weights [0:2047], weight_word', 'logic [255:0] weights [0:1023], weight_word')
    core = core.replace('wire [127:0] packed_tile = {clamped, pack_word[127:8]}',
                        'wire [255:0] packed_tile = {clamped, pack_word[255:8]}')
    core = core.replace('wire [9:0] weight_address = weight_base + (stage == DOWN ? {row[6:0], 3\'b0} : {row, 1\'b0}) + {7\'b0, tile};',
                        "wire [8:0] weight_address = weight_base[9:1] + (stage == DOWN ? {row[6:0], 2'b0} : {1'b0, row}) + {6'b0, tile};")
    core = core.replace("last_tile = stage == DOWN ? 3'd7 : 3'd1;", "last_tile = stage == DOWN ? 3'd3 : 3'd0;")
    core = core.replace("16'hffff", "32'hffffffff").replace("index[3:0] == 15", "index[4:0] == 31").replace("activation_tiles[index[6:4]]", "activation_tiles[index[6:5]]").replace('activation_tiles[tile]', 'activation_tiles[tile[1:0]]')
    rows = weight_path.read_text().split()
    assert len(rows) == 2048 and all(len(row) == 32 for row in rows)
    weight_path.write_text(''.join(rows[i+1] + rows[i] + '\n' for i in range(0, len(rows), 2)), encoding='ascii')
    return core, wide_mac(mac, 32)


def padded_wide_gemv(core, mac, weight_path, lanes):
    """One zero-padded word per 32-element row, full-width words for DOWN."""
    width = lanes*8
    groups = 128//lanes
    index_bits = lanes.bit_length() - 1
    core = core.replace('logic [127:0] activation_tiles [0:7]', f'logic [{width-1}:0] activation_tiles [0:{groups-1}]')
    core = core.replace('logic [127:0] pack_word', f'logic [{width-1}:0] pack_word')
    core = core.replace('logic [127:0] weights [0:2047], weight_word', f'logic [{width-1}:0] weights [0:1023], weight_word')
    core = core.replace('wire [127:0] packed_tile = {clamped, pack_word[127:8]}',
                        f'wire [{width-1}:0] packed_tile = {{clamped, pack_word[{width-1}:8]}}')
    offset = 256 + 32*groups
    for old, new in ((192,96), (256,128), (512,256), (768,offset)):
        core = core.replace(f'weight_base = {old};', f'weight_base = {new};')
    left_shift = groups.bit_length() - 1
    begin = core.index('    wire [9:0] weight_address')
    end = core.index('    wire [8:0] coeff_address', begin)
    core = core[:begin] + f"""    wire [8:0] weight_address = weight_base[8:0] +
        (stage == DOWN ? (9'(row) << {left_shift}) : 9'(row)) +
        9'(tile) + 9'(state == G_SEND && tile != last_tile);
""" + core[end:]
    core = core.replace("last_tile = stage == DOWN ? 3'd7 : 3'd1;", f"last_tile = stage == DOWN ? 3'd{groups-1} : 3'd0;")
    tile_index = 'tile[0]' if groups == 2 else '0'
    core = core.replace("16'hffff", f"{lanes}'h" + 'f'*(lanes//4)).replace('activation_tiles[tile]', f'activation_tiles[{tile_index}]')
    full_group = f'index[{index_bits}]' if groups == 2 else '0'
    core = replace(core, """if (index[3:0] == 15)
                        activation_tiles[index[6:4]] <= packed_tile;""", f"""if (input_count == 32 && index == 31)
                        activation_tiles[0] <= packed_tile >> {width-256};
                    else if (index[{index_bits-1}:0] == {lanes-1})
                        activation_tiles[{full_group}] <= packed_tile;""")
    core = replace(core, "tile <= tile + 1'b1;\n                        state <= G_FETCH;",
                   "tile <= tile + 1'b1;\n                        state <= G_SEND;")
    old_words = weight_path.read_text().split()
    remapped = []
    for profile in range(2):
        page = old_words[1024*profile:1024*(profile+1)]
        new_page = []
        for start, rows, elements in ((0,96,32), (192,32,32), (256,128,32), (512,32,128), (768,128,32)):
            words_per_tile = min(lanes, elements) // 16
            for row_base in range(start, start + rows*(elements//16), words_per_tile):
                joined = ''.join(reversed(page[row_base:row_base+words_per_tile]))
                new_page.append(joined.zfill(width//4))
        assert len(new_page) == offset + 128
        remapped.extend(new_page + ['0'*(width//4)] * (512-len(new_page)))
    weight_path.write_text('\n'.join(remapped) + '\n', encoding='ascii')
    return core, wide_mac(mac, lanes)


def gemv_prefetch(core):
    core = replace(core, "{7'b0, tile};", "{7'b0, tile} + 10'(state == G_SEND && tile != last_tile);")
    return replace(core, "tile <= tile + 1'b1;\n                        state <= G_FETCH;",
                   "tile <= tile + 1'b1;\n                        state <= G_SEND; // The next weight tile was read on this edge.")


def attention_prefetch(core):
    core = replace(core, "    wire [11:0] cache_address = {state == V_FETCH || state == V_ADD, key_position, feature};", """    wire next_k_lane = state == K_ADD && lane_index != 15;
    wire next_k_key = state == K_ADD && lane_index == 15 && key_position != last_position;
    wire next_v_key = state == V_ADD && key_position != last_position;
    wire [3:0] read_lane = next_k_lane ? lane_index[3:0] + 4'd1 :
                           next_k_key ? 4'd0 : lane_index[3:0];
    wire [5:0] read_key = key_position + 6'(next_k_key || next_v_key);
    wire [11:0] cache_address = {state == V_FETCH || state == V_ADD, read_key, head, read_lane};""")
    core = replace(core, 'K_ADD: begin\n                    state <= K_FETCH;', 'K_ADD: begin\n                    state <= K_ADD;')
    core = replace(core, "key_position <= key_position + 1'b1;\n                        state <= V_FETCH;",
                   "key_position <= key_position + 1'b1;\n                        state <= V_ADD;")
    return core


def divider2(divider):
    divider = replace(divider, 'wire [47:0] next_bits = {bits[46:0], take};', """wire [22:0] second_trial = {reduced[21:0], bits[46]};
    wire second_take = second_trial >= {1'b0, divisor};
    wire [22:0] second_reduced = second_take ? second_trial - {1'b0, divisor} : second_trial;
    wire [47:0] next_bits = {bits[45:0], take, second_take};""")
    return divider.replace('remaining <= 48;', 'remaining <= 24;').replace(
        'remainder <= reduced[21:0];', 'remainder <= second_reduced[21:0];')


def mac_pipeline(mac):
    mac = replace(mac, "    assign extended_tile = {{12{tile_sum[19]}}, tile_sum};", """    logic signed [19:0] registered_tile;
    logic registered_valid, registered_first, registered_last;
    always_ff @(posedge clk) begin
        if (reset) begin
            registered_valid <= 0;
        end else begin
            registered_tile <= tile_sum;
            registered_valid <= tile_valid;
            registered_first <= first_tile;
            registered_last <= last_tile;
        end
    end

    assign extended_tile = {{12{registered_tile[19]}}, registered_tile};""")
    return mac.replace('first_tile ? extended_tile', 'registered_first ? extended_tile').replace(
        'row_valid <= tile_valid && last_tile;', 'row_valid <= registered_valid && registered_last;').replace(
        'if (tile_valid) begin', 'if (registered_valid) begin').replace(
        'if (last_tile)', 'if (registered_last)')


def build(name):
    folder = BUILD / name
    rtl = folder / 'rtl'
    rtl.mkdir(parents=True, exist_ok=True)
    for path in SOURCE.glob('tinygpt_de1.*'):
        shutil.copy2(path, folder)
    for path in (SOURCE / 'rtl').glob('*.sv'):
        shutil.copy2(path, rtl)
    shutil.copytree(SOURCE / 'inference_rom', folder / 'inference_rom', dirs_exist_ok=True)
    core_path, mac_path, div_path = (rtl / n for n in ('tinygpt_core.sv', 'gemv_mac16.sv', 'attention_divider.sv'))
    core, mac, div = (p.read_text() for p in (core_path, mac_path, div_path))
    if name in ('lanes32', 'combined32'):
        core, mac = widen(core, mac, folder / 'inference_rom/weights.hex')
    if name in ('combined64', 'combined128'):
        lanes = int(name.removeprefix('combined'))
        core, mac = padded_wide_gemv(core, mac, folder / 'inference_rom/weights.hex', lanes)
    if name in ('gemv_prefetch', 'combined16'):
        core = gemv_prefetch(core)
    if name == 'combined32':
        core = replace(core, "+ {6'b0, tile};",
                       "+ {6'b0, tile} + 9'(state == G_SEND && tile != last_tile);")
        core = replace(core, "tile <= tile + 1'b1;\n                        state <= G_FETCH;",
                       "tile <= tile + 1'b1;\n                        state <= G_SEND;")
    if name in ('divider2', 'combined16', 'combined32', 'combined64', 'combined128'):
        div = divider2(div)
    if name in ('attention_prefetch', 'combined16', 'combined32', 'combined64', 'combined128'):
        core = attention_prefetch(core)
    if name == 'mac_pipeline':
        mac = mac_pipeline(mac)
    for path, code in zip((core_path, mac_path, div_path), (core, mac, div)):
        path.write_text(code, encoding='ascii')
    shutil.copy2(ROOT / 'tinygpt_cycle_profile_tb.sv', rtl)
    (folder / 'profile.do').write_text('''onerror {quit -force -code 1}
if {![file isdirectory work]} {vlib work}
vlog -sv rtl/gemv_mac16.sv rtl/attention_divider.sv rtl/tinygpt_core.sv rtl/tinygpt_cycle_profile_tb.sv
set test_args {}
if {[info exists env(TINYGPT_FULL)]} {set test_args +full}
vsim -onfinish stop -voptargs=+acc work.tinygpt_cycle_profile_tb {*}$test_args
run -all
if {[examine -radix unsigned /tinygpt_cycle_profile_tb/test_passed] ne "1"} {quit -force -code 1}
quit -force -code 0
''', encoding='ascii')


if __name__ == '__main__':
    for variant in VARIANTS + ('combined16', 'combined32', 'combined64', 'combined128'):
        build(variant)
