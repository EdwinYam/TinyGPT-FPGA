#include "runtime.hpp"
#include <algorithm>
#include <limits>
#ifdef _WIN32
#include <process.h>
#endif
namespace xpu {
using std::fill;
using std::copy;
static unsigned nextHandle=1,nextEvent=1; // single-threaded host API
static unsigned words(size_t bytes){
    require(bytes>0 && bytes<=16384 && !(bytes&1),"invalid Q8.8 byte count");
    return unsigned(bytes/2);
}
Runtime::Runtime(Backend b):backend(b),memory(65536),valid(65536),dirty(65536){
    require(b==CPU || b==DE1_SOC,"backend");
    resetQueue();
}
void Runtime::resetQueue(){
    queue.code.clear();used=0;
    for(int s=0;s<8;s++){last[s]=-1;waits[s]=0;eventIds[s]=0;}
    fill(dirty.begin(),dirty.end(),0);
}
void Runtime::cancel(){resetQueue();}
Runtime::Block Runtime::block(Buffer x)const{
    Blocks::const_iterator it=live.find(x.id);
    require(it!=live.end(),"invalid or freed buffer");return it->second;
}
Buffer Runtime::xpuMalloc(size_t bytes,int bank){
    unsigned n=words(bytes),best=65536,load=8193;
    require(bank>=-1 && bank<8,"bank");
    for(int b=0;b<8;b++){
        if(bank!=-1 && bank!=b)continue;
        unsigned base=ptr(b),cursor=base,busy=0;
        std::map<unsigned,unsigned> spans;
        for(Blocks::const_iterator it=live.begin();it!=live.end();++it){
            Block x=it->second;
            if(x.addr/8192==unsigned(b)){spans[x.addr]=x.count;busy+=x.count;}
        }
        for(std::map<unsigned,unsigned>::const_iterator it=spans.begin();it!=spans.end();++it){
            if(cursor+n<=it->first)break;
            cursor=it->first+it->second;
        }
        if(cursor+n<=base+8192 && busy<load){load=busy;best=cursor;}
    }
    require(best<65536 && nextHandle,"no contiguous bank space");
    Block x={best,n};Buffer handle(nextHandle++);live[handle.id]=x;
    fill(valid.begin()+best,valid.begin()+best+n,0);
    return handle;
}
void Runtime::xpuFree(Buffer x){
    Block b=block(x);xpuSynchronize();live.erase(x.id);
    fill(valid.begin()+b.addr,valid.begin()+b.addr+b.count,0);
}
void Runtime::readable(Block x,unsigned n)const{
    require(n<=x.count,"buffer bounds");
    for(unsigned i=x.addr;i<x.addr+n;i++)require(valid[i]||dirty[i],"uninitialized source");
}
void Runtime::xpuMemcpy(Buffer dst,const int16_t *src,size_t bytes){
    Block x=block(dst);unsigned n=words(bytes);
    require(src && n<=x.count,"upload bounds");
    xpuSynchronize();
    copy(src,src+n,memory.begin()+x.addr);fill(valid.begin()+x.addr,valid.begin()+x.addr+n,1);
}
void Runtime::xpuMemcpy(int16_t *dst,Buffer src,size_t bytes){
    Block x=block(src);unsigned n=words(bytes);
    require(dst!=0,"null destination");readable(x,n);xpuSynchronize();
    copy(memory.begin()+x.addr,memory.begin()+x.addr+n,dst);
}
unsigned Runtime::publish(unsigned s){
    uint32_t &w=queue.code[last[s]].w[0];
    if(w>>24)return w>>24;
    require(used!=255,"event capacity");
    unsigned bit=used+1;used|=bit;w|=bit<<24;return bit;
}
unsigned Runtime::xpuRecordEvent(unsigned s){
    require(s<8 && last[s]>=0 && !waits[s],"event needs a producer");
    const unsigned bit=publish(s);
    unsigned slot=0;
    while((1u<<slot)!=bit)++slot;
    if(!eventIds[slot]){
        require(nextEvent!=0,"event ID exhaustion");
        eventIds[slot]=nextEvent++;
    }
    return eventIds[slot];
}
void Runtime::xpuWaitEvent(unsigned s,unsigned id){
    require(s<8 && id,"invalid stream or event");
    for(unsigned i=0;i<8;i++)if(eventIds[i]==id){waits[s]|=1u<<i;return;}
    throw std::runtime_error("event from another launch or device");
}
void Runtime::submit(Instruction ins,Block out,unsigned n,unsigned s){
    require(s<8 && n<=out.count && queue.code.size()<255,"stream, destination or queue bounds");
    unsigned wait=waits[s];
    if(last[s]>=0){
        const Instruction &prev=queue.code[last[s]];
        // Same unit or a common bank is already serialized by the hardware.
        if(((prev.w[0]&255)==GEMM)!=((ins.w[0]&255)==GEMM)){
            unsigned mask[2]={0,0};
            for(int i=0;i<2;i++){
                const Instruction &v=i?ins:prev;unsigned op=v.w[0]&255;
                mask[i]=(1u<<((v.w[1]>>13)&7))|(1u<<((v.w[2]>>13)&7));
                if(op<=4 || op==RELU_GRAD)mask[i]|=1u<<(v.w[1]>>29);
            }
            if(!(mask[0]&mask[1])){
                wait|=publish(s);
            }
        }
    }
    ins.w[0]|=wait<<16;
    last[s]=int(queue.code.size());queue.enqueue(ins);waits[s]=0;
    fill(dirty.begin()+out.addr,dirty.begin()+out.addr+n,1);
}
static void dims(unsigned m,unsigned k,unsigned n){
    require(m && m<=255 && k && k<=255 && n && n<=255,"shape");
}
static void separate(unsigned a,unsigned b){
    require(a/8192!=b/8192,"bank conflict");
}
void Runtime::xpuGemm(Buffer a,Buffer b,Buffer d,unsigned m,unsigned k,unsigned n,unsigned flags,unsigned s){
    dims(m,k,n);Block x=block(a),y=block(b),z=block(d);
    separate(x.addr,y.addr);separate(x.addr,z.addr);separate(y.addr,z.addr);
    readable(x,m*k);readable(y,k*n);
    submit(Instruction(GEMM,x.addr,y.addr,z.addr,m,k,n,flags),z,m*n,s);
}
void Runtime::xpuVector(Opcode op,Buffer a,Buffer b,Buffer d,unsigned m,unsigned n,unsigned s){
    dims(m,1,n);require(op>=ADD && op<=RELU_GRAD,"vector opcode");
    Block x=block(a),z=block(d);unsigned rhs=0;
    separate(x.addr,z.addr);readable(x,m*n);
    if(op<=MUL || op==RELU_GRAD){
        Block y=block(b);readable(y,m*n);rhs=y.addr;
        separate(x.addr,y.addr);separate(y.addr,z.addr);
    }
    submit(Instruction(op,x.addr,rhs,z.addr,m,1,n),z,op==SUM?1:m*n,s);
}
void Runtime::xpuScale(Buffer a,int16_t q8,Buffer d,unsigned m,unsigned n,unsigned s){
    dims(m,1,n);Block x=block(a),z=block(d);readable(x,m*n);separate(x.addr,z.addr);
    submit(Instruction(SCALE,x.addr,uint16_t(q8),z.addr,m,1,n),z,m*n,s);
}
void Runtime::xpuRelu(Buffer a,Buffer d,unsigned m,unsigned n,unsigned s){
    xpuVector(RELU,a,Buffer(),d,m,n,s);
}
void Runtime::simulate(const Program& p){
    Simulator sim;
    for(unsigned i=0;i<65536;i++)if(valid[i])sim.upload(i,memory[i]);
    require(sim.run(p)==0,"simulator error");
    stats=Profile();stats.instructions=sim.issued;stats.macs=sim.macs;
    stats.elements=sim.elements;stats.events=sim.events;
    for(unsigned i=0;i<65536;i++)if(dirty[i])memory[i]=int16_t(sim.download(i));
}
void Runtime::xpuSynchronize(){
    for(int i=0;i<8;i++)require(!waits[i],"wait without consumer");
    if(queue.code.empty())return;
    Program p=queue;p.halt();
    if(backend==CPU)simulate(p);else hardware(p);
    for(unsigned i=0;i<65536;i++)if(dirty[i])valid[i]=1;
    resetQueue();
}
}


