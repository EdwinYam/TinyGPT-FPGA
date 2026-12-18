load_package insystem_source_probe
set hardware {DE-SoC [USB-1]}
set device [lindex [get_device_names -hardware_name $hardware] end]
set index -1
foreach instance [get_insystem_source_probe_instance_info -hardware_name $hardware -device_name $device] {
    if {[lindex $instance 3] eq "TGPT"} {
        set index [lindex $instance 0]
    }
}
if {$index < 0} { error "TGPT inference probe is missing" }

# The FPGA takes up to 16 prompt characters and generates OUTPUT_CHARS.
set OUTPUT_CHARS 24

# TGPT probe (256 bits): 5447 | cycles[31:0] | received[5:0] done busy length[5:0] ack 0 | story (24 bytes)
proc read_status {} {
    global index
    set raw [string tolower [read_probe_data -instance_index $index -value_in_hex]]
    if {[string length $raw] != 64 || [string range $raw 0 3] ne "5447"} {
        error "Invalid inference status: $raw"
    }
    scan [string range $raw 4 11] %x cycles
    scan [string range $raw 12 15] %x flags
    return [list $cycles [expr {$flags >> 10}] [expr {($flags >> 9) & 1}] \
        [expr {($flags >> 8) & 1}] [expr {($flags >> 2) & 63}] \
        [expr {($flags >> 1) & 1}] [string range $raw 16 63]]
}

proc command {op byte} {
    global index toggle
    # Stage the payload while the FPGA still sees the previous request bit.
    set staged [format %03x [expr {($toggle << 10) | ($op << 8) | $byte}]]
    write_source_data -instance_index $index -value $staged -value_in_hex
    set toggle [expr {1 - $toggle}]
    set value [format %03x [expr {($toggle << 10) | ($op << 8) | $byte}]]
    write_source_data -instance_index $index -value $value -value_in_hex
    for {set retry 0} {$retry < 100} {incr retry} {
        set status [read_status]
        if {[lindex $status 5] == $toggle} { return $status }
        after 1
    }
    error "The FPGA did not acknowledge operation $op"
}

proc run_vectors {} {
    global toggle argc argv OUTPUT_CHARS
    set toggle [lindex [read_status] 5]
    set handle [open inference_rom/board_vectors.txt r]
    set vectors [read $handle]
    close $handle
    set run_count 0
    foreach line [split [string trim $vectors] "\n"] {
        lassign $line prompt expected profile
        if {$argc > 1 && $profile ne [lindex $argv 1]} { continue }
        if {$argc > 0 && [binary format H* $prompt] ne [lindex $argv 0]} { continue }
        set status [command 3 0]
        if {[lindex $status 4] != 0 || [lindex $status 2] != 0} { error "Reset failed" }
        set count 0
        foreach digit [regexp -all -inline {..} $prompt] {
            scan $digit %x byte
            set status [command 1 $byte]
            incr count
            if {[lindex $status 4] != $count} { error "Prompt byte $count was not accepted" }
        }
        set status [command 2 $profile]
        for {set retry 0} {$retry < 100 && ([lindex $status 2] == 0 || [lindex $status 1] != $OUTPUT_CHARS)} {incr retry} {
            after 5
            set status [read_status]
        }
        lassign $status cycles received done busy length ack observed
        if {!$done || $busy || $received != $OUTPUT_CHARS || $length != $count || $cycles <= 0} {
            error "Incomplete FPGA inference: $status"
        }
        if {$observed ne $expected} {
            error "Profile $profile prompt '$prompt': got $observed, expected $expected"
        }
        incr run_count
        puts "CYCLE,$profile,$prompt,$cycles"
        puts [format "PASS profile=%s prompt=%s continuation=%s cycles=%d time=%.3f ms hex=%s" \
            $profile [list [binary format H* $prompt]] [list [binary format H* $observed]] \
            $cycles [expr {$cycles / 50000.0}] $observed]
    }
    if {$run_count == 0} { error "No verification prompt matched" }
    puts "PASS $run_count FPGA continuations matched the fixed-point Python reference"
}

puts "Testing $hardware / $device"
start_insystem_source_probe -hardware_name $hardware -device_name $device
set result [catch {run_vectors} message]
end_insystem_source_probe
if {$result} { error $message }


