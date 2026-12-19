"""D6 compiler boundary: check the allocated tensor IR, emit 32-bit companion words."""
from dataclasses import dataclass, replace
from pathlib import Path
import argparse

HERE = Path(__file__).resolve().parent
ROM = HERE.parent / "d3/fastprog.hex"

@dataclass(frozen=True)
class Op:
    opcode: int
    src: int
    rhs: int
    dst: int
    param: int
    rows: int

    @classmethod
    def decode(cls, word):
        if not 0 <= word < 1<<96 or word & ((1<<87)|(1<<71)|(1<<55)|0xe000):
            raise ValueError("invalid or reserved bits")
        return cls(word>>88,(word>>72)&32767,(word>>56)&32767,(word>>40)&32767,
                   (word>>16)&0xffffff,word&8191)

    def encode(self):
        word = self.opcode<<88 | self.src<<72 | self.rhs<<56 | self.dst<<40 | self.param<<16 | self.rows
        if Op.decode(word)!=self:
            raise ValueError("field overflow")
        return word

@dataclass(frozen=True)
class Allocation:
    group: int
    rows: int
    bank_b: int
    a_in: int
    a_out: int
    physical: int
    kind: int

# Each entry certifies the Qwen layout, including the in-place residual alias.
SLOTS = {26: Allocation(1,896,6016,0,6912,0,11),
         33: Allocation(2,4864,13568,8704,8704,3072,12),
         37: Allocation(4,896,18432,6912,0,0,11)}

def lower_pair(pc, tensor, vector, shape, strides, *, exclusive):
    """shape/strides describe the logical contiguous [batch, output] vector."""
    s = SLOTS.get(pc)
    if not s or not exclusive or shape!=(2,s.rows) or strides!=(s.rows,1):
        raise ValueError("requires exclusive contiguous [2,N] and a supported slot")
    if tensor.opcode!=15 or tensor.dst!=s.bank_b or tensor.rows!=s.rows:
        raise ValueError("producer is not the allocated paired GEMV")
    if (vector.opcode,vector.src,vector.rhs,vector.dst,vector.rows)!=(
        s.kind,s.a_in,s.bank_b,s.a_out,s.rows):
        raise ValueError("dependency, alias or operation mismatch")
    if s.physical+s.rows>8192 or 2*s.rows>9728 or vector.param+s.rows>16384:
        raise ValueError("bank or page overflow")
    kind = {11:1,12:2}[vector.opcode]
    return s.group<<29 | kind<<27 | s.physical<<14 | vector.param

def compile_schedule(rom):
    words = [int(x,16) for x in rom.read_text().split()]
    if len(words)!=64:
        raise ValueError("expected 64 instructions")
    ops = [Op.decode(w) for w in words]
    if [op.encode() for op in ops]!=words:
        raise ValueError("ROM round trip")
    out = [0]*64
    for pc,s in SLOTS.items():
        out[pc]=lower_pair(pc,ops[pc],ops[pc+1],(2,s.rows),(s.rows,1),exclusive=True)
    return ops,"".join(f"{x:08X}\n" for x in out)

def test(ops):
    for pc,s in SLOTS.items():
        t,v = ops[pc:pc+2]
        for bad,shape,strides,safe in (
            (replace(v,rhs=v.rhs+1),(2,s.rows),(s.rows,1),True),
            (replace(v,param=16383),(2,s.rows),(s.rows,1),True),
            (v,(1,s.rows),(s.rows,1),True),(v,(2,s.rows),(1,2),True),
            (v,(2,s.rows),(s.rows,1),False)):
            try:
                lower_pair(pc,t,bad,shape,strides,exclusive=safe)
            except ValueError:
                continue
            raise ValueError("unsafe pairing accepted")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--emit",action="store_true")
    args=parser.parse_args()
    ops,image=compile_schedule(ROM)
    test(ops)
    path=HERE/"schedule.hex"
    if args.emit:
        path.write_text(image)
    if image!=path.read_text():
        raise ValueError("stale companion ROM")
    print("PASS 64 ISA round trips, 3 pair descriptors, 15 hazard/shape rejections")
