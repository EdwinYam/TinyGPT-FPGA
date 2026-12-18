# Generate one continuation using the same JTAG test used for inference.
if {$argc == 0} {
    set argc 2
    set argv {Once 0}
} elseif {$argc != 2} {
    error "Usage: read_board_marquee.tcl ?prompt profile?"
}
source read_board_inference.tcl

set display_index -1
foreach instance [get_insystem_source_probe_instance_info -hardware_name $hardware -device_name $device] {
    if {[lindex $instance 3] eq "DISP"} {
        set display_index [lindex $instance 0]
    }
}
if {$display_index < 0} { error "DISP probe missing" }

# DISP probe (50 bits): paused | offset[6:0] | six 7-bit HEX glyphs
proc read_display {} {
    global display_index
    set raw [read_probe_data -instance_index $display_index -value_in_hex]
    if {[scan $raw %llx number] != 1} { error "Invalid display status: $raw" }
    return [list [expr {($number >> 49) & 1}] [expr {($number >> 42) & 127}] \
        [expr {$number & ((1 << 42) - 1)}]]
}

# The marquee loop is: prompt, generated text, six blank cells.
proc check_frame {status} {
    global display_cells
    lassign $status paused offset measured
    set loop [string length $display_cells]
    if {$offset >= $loop} { error "Invalid marquee offset: $offset (loop $loop)" }
    set glyphs [dict create " " 0x7f A 0x08 B 0x03 C 0x46 D 0x21 E 0x06 F 0x0e \
        G 0x10 H 0x09 I 0x79 J 0x61 K 0x0a L 0x47 M 0x2a N 0x2b O 0x40 \
        P 0x0c Q 0x18 R 0x2f S 0x12 T 0x07 U 0x41 V 0x63 W 0x6a X 0x09 Y 0x11 Z 0x24 \
        0 0x40 1 0x79 2 0x24 3 0x30 4 0x19 5 0x12 6 0x02 7 0x78 8 0 9 0x10 \
        . 0x77 , 0x77 _ 0x77 \" 0x5f ' 0x5f "\t" 0x7f "\n" 0x7f "\r" 0x7f]
    set expected 0
    for {set column 0} {$column < 6} {incr column} {
        set ascii [string toupper [string index $display_cells [expr {($offset + $column) % $loop}]]]
        set glyph 0x3f
        if {[dict exists $glyphs $ascii]} { set glyph [dict get $glyphs $ascii] }
        set expected [expr {($expected << 7) | $glyph}]
    }
    if {$measured != $expected} {
        error [format "Offset %d: read %011x, expected %011x" $offset $measured $expected]
    }
}
proc test_marquee {} {
    global toggle display_cells argv
    set status [read_status]
    set toggle [lindex $status 5]
    set display_cells "[lindex $argv 0][binary format H* [lindex $status 6]]      "
    set first [read_display]
    check_frame $first
    after 520
    set running [read_display]
    check_frame $running
    if {[lindex $running 0] || [lindex $running 1] == [lindex $first 1]} {
        error "Marquee did not advance"
    }
    command 0 0
    set frozen [read_display]
    check_frame $frozen
    after 520
    if {![lindex $frozen 0] || [read_display] ne $frozen} {
        error "Paused frame changed"
    }
    command 0 0
    after 520
    set resumed [read_display]
    check_frame $resumed
    if {[lindex $resumed 0] || [lindex $resumed 1] == [lindex $frozen 1]} {
        error "Marquee did not resume"
    }
    puts [format "PASS FPGA HEX frames: offset %d -> %d, paused at %d, resumed at %d" \
        [lindex $first 1] [lindex $running 1] [lindex $frozen 1] [lindex $resumed 1]]
}

start_insystem_source_probe -hardware_name $hardware -device_name $device
set result [catch {test_marquee} message]
end_insystem_source_probe
if {$result} { error $message }



