#ifndef XPU_RUNTIME_HPP
#define XPU_RUNTIME_HPP
#include "../xpu.hpp"
#include <map>
#include <stddef.h>

namespace xpu {
enum Backend { CPU, DE1_SOC };
struct Buffer {
    unsigned id;
    explicit Buffer(unsigned value=0):id(value){}
};
struct Profile {
    unsigned cycles, instructions, macs, elements, busyOverlap, stalls, events, parallel;
    Profile():cycles(0),instructions(0),macs(0),elements(0),busyOverlap(0),stalls(0),events(0),parallel(0){}
};
class Runtime {
    struct Block {unsigned addr,count;};
    typedef std::map<unsigned,Block> Blocks;
    Backend backend;
    Blocks live;
    std::vector<int16_t> memory;
    std::vector<unsigned char> valid,dirty;
    Program queue;
    int last[8];
    unsigned waits[8],used,eventIds[8];
    unsigned publish(unsigned stream);
    Profile stats;
    Runtime(const Runtime&);
    Runtime& operator=(const Runtime&);
    Block block(Buffer x) const;
    void readable(Block x,unsigned n) const;
    void resetQueue();
    void submit(Instruction ins,Block out,unsigned count,unsigned stream);
    void simulate(const Program& p);
    void hardware(const Program& p);
public:
    explicit Runtime(Backend b=CPU);
    // Sizes are bytes. Bank=-1 chooses the least occupied suitable bank.
    Buffer xpuMalloc(size_t bytes,int bank=-1);
    void xpuFree(Buffer x);
    void xpuMemcpy(Buffer dst,const int16_t *src,size_t bytes);
    void xpuMemcpy(int16_t *dst,Buffer src,size_t bytes);
    void xpuGemm(Buffer a,Buffer b,Buffer d,unsigned m,unsigned k,unsigned n,
                 unsigned flags=NORMAL,unsigned stream=0);
    void xpuVector(Opcode op,Buffer a,Buffer b,Buffer d,unsigned m,unsigned n,unsigned stream=0);
    void xpuScale(Buffer a,int16_t q8,Buffer d,unsigned m,unsigned n,unsigned stream=0);
    void xpuRelu(Buffer a,Buffer d,unsigned m,unsigned n,unsigned stream=0);
    unsigned xpuRecordEvent(unsigned stream);
    void xpuWaitEvent(unsigned stream,unsigned event);
    void xpuSynchronize();
    void cancel();
    Profile profile()const{return stats;}
    unsigned deviceAddress(Buffer x)const{return block(x).addr;}
};
}
#endif

