# DE1-SoC JTAG DDR3 lab

Keep this board dedicated to the test. No Linux or SD is involved.
This benchmark overwrites DDR3 at 0x10000000 through 0x1fffffff.
The board image is volatile. No flash writing is required.

## HPS initialization
From this folder with Quartus 20.1 bin64 on PATH and the DE-SoC first
on the JTAG chain, use quartus_stp -t for each Tcl file.
load.tcl halts CPU0, checks the DE1-SoC S-record checksums, loads OCRAM
and verifies the image word by word. start.tcl enters the SPL and reads
the debug status. Verify the halted PC at the SPL breakpoint before
smoke.tcl. This smoke test writes and restores four address-dependent
words twice using the HPS debug access port. It does not measure FPGA speed.

The portable ARM tools and SPL come from the FPGAcademy 21.1 UPDS
package. The Windows installer was extracted without running its setup.
The HPS debug access path uses Quartus STP directly, with no driver change.
OpenOCD is not required for this path.

## FPGA test
board.sv uses the DE1-SoC 50 MHz oscillator and a 100 MHz PLL.
The generated F2SDRAM Avalon-MM port is 256 bits and word addressed.
Each request transfers 16 beats. The pattern depends on the beat and
lane. Reads are compared in hardware, including the final beat.
The cycle counters exclude System Console traffic. Write timing ends
at the last accepted beat and does not include draining posted writes.
Read timing includes response latency and any write-to-read turnaround.
The JTAG register bank returns ID, state, write cycles, read cycles,
error count, issued words, received words and current cycles at offsets
0 through 28. A write of 0 or 1 at offset 0 selects 1 MiB or 256 MiB.
The older ddr_probe.sv and tb.sv are a synthetic read-only simulation.
They do not implement the hardware benchmark.

## Actual FPGA builds
Use ../../d3/fabric.qpf and ../../d3/burst.qpf. The older board and ddr
projects include unnecessary HPS I/O initialization and are not the builds
used for measurement. The working designs instantiate the generated
memsys_ARM_A9_HPS_fpga_interfaces directly. The failed Nios II software
generation path is not part of either hardware build.
The FPGA-only Quartus projects use the Intel Avalon-MM port and JTAG IP.
fabric.sv selects 100 MHz and 16 beats. burst.sv selects 125 MHz and 64.
DDR3 stays configured by the same board SPL. Only reconfigure when idle.

After initialization and a successful smoke test, use PowerShell 7

    ./retest.ps1 -Image fabric
    ./retest.ps1 -Image burst

These commands reset the FPGA ports, program a volatile SRAM image, apply
the controller mapping, enable 0x1ff, run the benchmark, and check 36 words
independently over the HPS debug port. The ARM core stays halted.
The corresponding logs in this directory contain the measured data.
The logs inside d3 are Quartus compilation logs, not runtime measurements.
The scripts assume an idle, dedicated DE1-SoC. Each run overwrites the
test region and the corresponding logs. Never run on a live OS.
