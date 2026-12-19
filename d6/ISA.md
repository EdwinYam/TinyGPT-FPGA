# XPU v0.1 — scheduled instruction and memory contract

## Scope

A 64-slot Harvard instruction store. Each slot combines the existing D5
96-bit microinstruction with a 32-bit scheduling descriptor, fetched together.
PC is a slot index. There is one matrix producer and at most one dependent
vector consumer. The current image uses the Qwen loop sequencer and D5
address mapping. The host cannot upload arbitrary code or run arbitrary
Python operators. No cache coherence, virtual memory or device allocator.

| Base bits | Meaning |
|---|---|
| 95:88 | opcode |
| 86:72, 70:56, 54:40 | logical src, rhs, dst, interpreted per opcode |
| 39:16 | immediate or page/matrix offset |
| 12:0 | element count or transfer length |
| 87, 71, 55, 15:13 | reserved zero |

Linked subset: 0x0f GEMV (src = 128-element groups per row, rhs = bias
index, dst = logical output, param = layer-relative DDR beat, rows = N).
0x0b ADD consumes two signed Q16.16 words with 32-bit wrap. 0x0c consumes
gate and up, with a Q16.16 sigmoid LUT, truncates after each fixed-point
product, then scales by page[param+i]. It records the absolute peak per
sequence. Scalar quantization waits for both peaks. The serial fallback
remains present at PC+1. Other opcodes keep D5 semantics.

| Companion bits | Meaning |
|---|---|
| 31:29 | one-hot capability group, zero disables linking |
| 28:27 | 1 ADD, 2 scaled SiLU(gate) × up |
| 26:14 | physical A word offset within each sequence |
| 13:0 | layer page word offset, ignored for ADD |

| PC | Consumer | Word | Mapping |
|---|---|---|---|
| 26 | 27 | 28000000 | O → residual, N=896 |
| 33 | 34 | 53000E00 | up → gate, N=4864 |
| 37 | 38 | 88000000 | down → residual, N=896 |

The effective link is enabled by intersection with the idle-only mask.
Active links consume PC+1 and resume at PC+2 after the join. Serial
execution advances to PC+1. The companion ROM is trusted at synthesis.
Do not feed it unvalidated words. isa.py checks ROM field widths, shape,
physical capacity and the three supported allocation certificates. It
requires the caller to establish exclusivity and liveness.

## Ordering, banking and hazards

DDR addresses in the hardware are 32-byte beats. Read bursts contain
16 beats. Weights and embedding are read-only. Sequence A owns KV bytes
[0x0d000000,0x0d300000), B [0x0d300000,0x0d600000). Both advance together.
No concurrent host/ARM access. Status IDLE plus two clocks publishes D4
counters and result buffers to the JTAG host. Starting a command resets
counters. No atomic live read or interrupts.

Scratch addresses are 32-bit words. Logical tensor shape [2,N] with
contiguous strides [N,1] maps to A[8192*lane+base+i] and B[2*i+lane].
A has 16384 words, B 9728. The 16384-word page is immutable during a pair.
All RMW operations overwrite only their own A element after reading it.
No strides, broadcasts, nonexclusive aliases or out-of-order B commits.

* Release: GEMV commits B in order A0,B0,A1,B1,... and increments produced.
* Acquire: issue only when issued < produced. A same-cycle write cannot
  release an element for immediate read. The tensor postprocessor has
  priority. A vector slot reads A, B and the page together.
* Each operation carries pipeline control. Both issue paths have the same
  11-cycle latency to store. A valid shift register carries ownership.
  No early recycling of A, B, page or activation storage.
* Join: the final vector store releases the pair after 2N ordered writes.
  The controller also waits for the final tensor result and DDR tail.
  No new instruction may fetch a dependent result before this barrier.
* Generalizing beyond one outstanding pair requires explicit buffer IDs,
  versioned producer events and a check for outstanding readers before
  reclaiming storage. These are future extensions.

## D4-compatible telemetry

Keep 0x1000–0x10fc unchanged. STREAM counts only standalone STREAM cycles.
JOIN_VEC belongs to the producer phase. D6 additional words at 0x1100:

| Byte offset | Meaning |
|---|---|
| +0 | 0x44360001 |
| +4 | enabled group mask |
| +8 | asynchronous vector elements issued |
| +12 | issues while controller in MAT |
| +16 | ready consumer blocked by tensor result |
| +20 | cycles in JOIN_VEC |
| +24 | vector writes retired |
| +28 | completed joins |
| +32 | vector issue concurrent with actual MAC fire or replay |

These events overlap. MAT residency alone does not prove simultaneous
arithmetic. Use +32 to identify same-cycle issue and compare serial and
parallel runs on the same image for net savings. All counters wrap at 2^32.

## Boundary for a TinyTorch backend

Match a linear projection followed by add or gated activation. After
layout and liveness analysis, call lower_pair in isa.py on the allocated
producer and consumer. Example for the existing up projection:

    from isa import compile_schedule, lower_pair, ROM
    ops, _ = compile_schedule(ROM)
    word = lower_pair(33, ops[33], ops[34], (2,4864), (4864,1), exclusive=True)
    assert word == 0x53000E00

Use serial execution on failed pairing only if the underlying serial
operation is supported. Otherwise the framework needs a host fallback.
This contract targets inference. No autograd, optimizer or Python device
registration is included.
