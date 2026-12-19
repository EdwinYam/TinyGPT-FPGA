# D5 paired decoder

A fixed batch of two, derived from D4 at 110 MHz. See [results](RESULTS.md).
The decoder accepts two independent seeds at a common position. It advances
both in lockstep and commits both IDs at the same instruction boundary.
No dynamic admission or independent early retirement. This image does not
implement the old scratch dump or single-sequence mode. Use D4 for batch 1.

## Datapath and XPU reuse contract

* One 512-bit W4 group needs two DDR beats. Issue it with vector A on fire,
  then with vector B on replay. No second complete group can arrive in
  between. Hold scale and end-of-row through both cycles. The second read
  uses saved_grp, including on the last group of a row.
* shared128.sv rotates two accumulators only on valid products. Invalid
  cycles preserve both. The tag is implicit in strict A,B ordering.
  A future reordering XPU will need explicit sequence and destination tags.
* Dot result issue and retirement advance independently. Increment the
  column and output indices only after B. Align the per-sequence quantization
  step with the second stage of vec0. Broadcast scale and bias to both lanes.
* Serialize vector/scalar instructions, separate RMS and activation state,
  and pack two activation banks in one wide SRAM. Scratch A uses 8192 words
  per lane. At PC 27 the residual is updated in place. PC 29 uses offset
  1792 for the normalized value. Gate uses 3072..7935. Up, O and down live
  in B indexed by {element,lane}. These aliases depend on fastprog.hex.
* Serialize attention after both Q/K/V streams have retired. Raw Q/K/V are
  banked. Each sequence reuses the same attention workspace. KV byte ranges
  are [0x0d000000,0x0d300000) and [0x0d300000,0x0d600000).
* Reuse the [D4 events](../d4/README.md). The tokens counter measures
  completed pairs, not individual outputs. Divide matrix beats by twice
  the number of pairs for bytes per output. Word 11 counts both MAC issues.
  The active position timer excludes one restart clock between positions.

## Host interface

Verify 0x44350002 at byte address 0x2000. While idle set seed B at 0x80,
then launch A with the D3 command at 0. To continue at a new position
write both new inputs. Bit 30 forces fixed-length output in the test.
Without it the pair stops when either lane reaches a special token.
Read IDs, score checksums and maxima from 0x400/0x800/0xa00 for A and
0x2400/0x2800/0x2a00 for B. Pair cycles at 0x600. D4 counters at 0x1000.

## Reproduction

On Windows with Quartus Lite 20.1 and PowerShell 7, from d5.
The build uses ../d3 ROMs and ../d4/build/{bridge,ramip} generated IP.
For a fresh checkout first follow ../d4/README.md to build D4.
Only program the dedicated DE1-SoC with halted ARM, resident D3 outgptq
and embedding, and both KV ranges reserved. Programming changes volatile
configuration. Captures replace data/d4-* and data/d5-* respectively.
Archive old data before repeating. -Baseline selects D4. Omit -Program
when the desired image is already resident.

    ./build.ps1
    vlib work
    vlog -sv shared128.sv test_pairs.sv
    vsim -c test_pairs -do "run -all; quit -f"
    ./measure.ps1 -Baseline -Program
    ./measure.ps1 -Program
    python analyze.py

Only the last command is needed for offline checking (standard Python 3.10+).
Wall time begins at command launch after setting B and ends after reading
all IDs. It excludes upload, programming, extra counters and diagnostic
readback. First-token and subsequent intervals are internal timings. The
host reads IDs at the end of a run, not as a live token stream.

For the position-one regression, run from d5 after building. The test
initializes the decoder at the end of the V projection and exercises
both attention passes with opposite values and randomized return gaps.

    cd build
    vlib work
    vlog -sv dec128.sv context128.sv shared128.sv ovec.sv ../test_attention.sv
    vsim -c test_attention -do "run -all; quit -f"

The fastmap.hex warning reflects extra padding after the 24 layer entries.
