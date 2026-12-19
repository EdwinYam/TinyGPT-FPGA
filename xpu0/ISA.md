# XPU-0 ISA 1.0 and memory model

The instruction stream, shapes, dependencies and local pointers are runtime
data. There are no Qwen PC special cases. A device accepts one independent
command buffer at a time. The first program word is slot 0 on every launch.

## 128-bit encoding

Four 32-bit Avalon writes in increasing address order. Each field is unsigned
except the SCALE coefficient. A literal HALT has word 0 = 255, other words 0.

| Word | bits 31..24 | 23..16 | 15..8 | 7..0 |
|---|---|---|---|---|
| 0 | publish mask | wait mask | flags | opcode |
| 1 | B high | B low | A high | A low |
| 2 | M high | M low | D high | D low |
| 3 | N high | N low | K high | K low |

M,K,N must each be in 1..255. Every vector instruction requires K=1,
flags=0, row-major contiguous M×N inputs and output, except scalar SUM.
For GEMM set flag bit 0 to transpose A and bit 1 to transpose B. Other
bits are zero. Output always has row-major shape M×N. Use N=1 for GEMV.

| Op | Name | Semantics |
|---:|---|---|
| 1 | GEMM | op(A)[M,K] @ op(B)[K,N] |
| 2 | ADD | A+B |
| 3 | SUB | A-B |
| 4 | MUL | elementwise A×B |
| 5 | RELU | max(A,0) |
| 6 | COPY | A |
| 7 | SUM | sum of all A, one word at D |
| 8 | RELU_GRAD | B when A>0, otherwise zero |
| 9 | SCALE | A times signed immediate in B field |
| 255 | HALT | drain both engines, publish results, ignore other fields |

All tensor elements are signed 16-bit Q8.8. Store saturates to [-32768,32767]
in raw units. MUL and SCALE compute floor(raw_product/256). GEMM sums the
full products in a signed 48-bit accumulator, then shifts once. SUM reduces
in 48 bits and saturates once. No bias, implicit broadcast or stochastic rounding.

## Memory and synchronization

Each 16-bit element address is bank[15:13] + index[12:0]. Eight banks of
8192 elements give 128 KiB of explicit SRAM. No allocation, cache or host
virtual address translation in hardware. Leave each live allocation within
one bank and initialize every read. Hardware does not track initialization.
The simulator traps undefined reads. RAM contents persist between launches
but are unspecified after programming. Each input bank and the destination
bank must be distinct inside an instruction. This rule also excludes A×A.
Use COPY first or pack another copy. No in-place writes. Bounds use physical
element counts, including transposes. No DDR access or DMA in this revision.

The scheduler issues in order. GEMM goes to the tensor engine and all other
compute to the vector engine. A command acquires the union of all banks it
reads and writes until the cycle committing the final store. This excludes
RAW, WAR, WAW and read/read sharing. A younger disjoint command can execute
alongside the older one on the other unit. A blocked command prevents bypass.
The engines pipeline one multiply or element per cycle after launch. The
functional simulator is serial because simultaneously active commands cannot
observe each other's memory writes.

Wait and publish each name a subset of eight events. Every wait bit must have
a previously dispatched producer. Publish bits must be unique per launch.
An event becomes visible following the last store, remains set until the next
launch, and can have multiple consumers. Wait for all selected bits.
A fresh launch clears events and counters. HALT and fault complete only after
all accepted work drains. An error is not a transaction rollback. An invalid
command does not issue. A valid non-HALT in the last slot executes then faults.
Always emit HALT. Hardware cannot detect a truncated upload before encountering
the unwritten slot. An unterminated short file is rejected by the C++ host.

## Avalon-MM register map (byte addresses)

Use aligned full 32-bit accesses. Host uploads are accepted only while idle.
Poll status before launching or reading results. Do not access SRAM while busy.

| Address | Access | Meaning |
|---|---|---|
| 0 | R/W | ID 0x58505530, write 1 to launch |
| 4 | R | bit 0 busy, bits 15:8 error, bits 23:16 PC |
| 8,12 | R | elapsed core cycles, issued compute instructions |
| 16,20 | R | tensor MACs and vector input elements |
| 24,28 | R | simultaneous busy cycles, blocked dispatch cycles |
| 32,36 | R | completed event bits, simultaneous operand issue cycles |
| 0x1000..0x1fff | W | 256 instruction slots, 16 bytes per slot |
| 0x40000..0x7ffff | R/W | one element per 32-bit transfer, low half, read zero-extended |

Counters are unsigned modulo 2^32. Counter 36 excludes pipeline fill/drain.
Counters are stable when idle. Error codes: 1 bad opcode, 2 dimensions/flags,
3 bank overflow, 4 bank alias, 5 missing producer or event redefinition,
6 missing HALT at slot 255. No interrupts, cancellation or preemption.

## Compiler and runtime boundary

xpu.hpp exposes element pointers, Program::gemm, Program::vec, halt,
Simulator::upload/run/download. A backend should normalize row-major layouts,
assign banks by lifetime, materialize unsupported views, check quantization,
and return unsupported nodes to the host. Map Linear weights [N,K] with
TRANS_B. Backprop uses TRANS_A for dW and TRANS_B for dX when W is [K,N].
Treat event reuse as a command-buffer boundary. The current training example
emits the backward graph explicitly. Q8.8 truncation is not differentiable,
and the example uses the real-valued Linear and ReLU derivative formulas.
An actual TinyTorch device, general autograd integration, host allocator,
CUDA compatibility, and multiple runtime streams remain outside this ABI.
