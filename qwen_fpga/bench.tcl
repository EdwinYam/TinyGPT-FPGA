cd [file dirname [info script]]
proc loadhex {name} {
 set f [open $name r]
 set data [split [string trim [read $f]] "\n"]
 close $f
 return $data
}
proc test {m} {
 set magic [master_read_32 $m 0 1]
 puts "ID=$magic"
 if {$magic != 0x5157454e} {error "Incorrect board image"}
 set gold [loadhex reference.hex]
 set w {}
 set sum 0
 foreach h [loadhex weights.hex] {
  set n 0x[string trim $h]
  lappend w $n
  set sum [expr {($sum+$n)&0xffffffff}]
 }
 if {[llength $w]!=100352 || [llength $gold]!=896} {error "File length"}
 foreach chunk {1024 8192 100352 100352 100352 100352 100352} {
  master_write_32 $m 0 {1}
  set t [clock milliseconds]
  if {$chunk==100352} {
   master_write_from_file $m weights.bin 1048576
  } else {
  for {set i 0} {$i<100352} {incr i $chunk} {
   master_write_32 $m [expr {1048576+4*$i}] [lrange $w $i [expr {$i+$chunk-1}]]
  }
  }
  set dt [expr {[clock milliseconds]-$t}]
  set stats [master_read_32 $m 4 4]
  puts "stats=$stats elapsed_ms=$dt"
  lassign $stats words rows check cycles
  if {$words!=100352 || $rows!=896 || ($check&0xffffffff)!=$sum} {error "stream mismatch"}
  set got [master_read_32 $m 4096 896]
  if {[llength $got]!=896} {error "short read"}
  set f [open fpga.hex w]
  set bad 0
  foreach a $got b $gold {
    puts $f [format %08X [expr {$a&0xffffffff}]]

    set ref 0x[string trim $b]
    if {($a&0xffffffff)!=$ref} {incr bad}
  }
  close $f
  if {$bad} {error "$bad incorrect rows"}
  puts [format "PASS 896/896 chunk_bytes=%d host_ms=%d MB/s=%.5f cycles=%d FPGA_MB/s=%.5f" [expr {$chunk*4}] $dt [expr {401.408/$dt}] $cycles [expr {401408.0*50/$cycles}]]
 }
}
if {[catch {
 set paths [get_service_paths master]
 puts "masters=$paths"
 if {[llength $paths]!=1} {error "Expected one master"}
 set m [lindex $paths 0]
 open_service master $m
 test $m
 close_service master $m
} msg]} {puts "FAILED $msg"; puts $errorInfo; error $msg}


