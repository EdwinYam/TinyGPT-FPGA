#ifndef XPU0_H
#define XPU0_H
#include <stdint.h>
#include <vector>
#include <stdexcept>
#include <fstream>
#include <string>
namespace xpu {
enum Opcode { GEMM=1, ADD, SUB, MUL, RELU, COPY, SUM, RELU_GRAD, SCALE, HALT=255 };
enum Layout { NORMAL=0, TRANS_A=1, TRANS_B=2 };
inline void require(bool ok,const char* msg) { if(!ok) throw std::runtime_error(msg); }
inline unsigned ptr(unsigned bank,unsigned offset=0) {
    require(bank<8 && offset<8192,"invalid bank address");
    return bank*8192+offset;
}
inline int signed16(unsigned x) {return int(x&32767)-int(x&32768);}
struct Instruction {
    uint32_t w[4];
    Instruction() {}
    Instruction(unsigned op,unsigned a,unsigned b,unsigned dst,unsigned m,unsigned k,unsigned n,
                unsigned flags=0,unsigned wait=0,unsigned signal=0) {
        require(op<256 && a<65536 && b<65536 && dst<65536 && m<65536 &&
                k<65536 && n<65536 && flags<4 && wait<256 && signal<256,"field overflow");
        w[0]=op|(flags<<8)|(wait<<16)|(signal<<24);
        w[1]=a|(b<<16); w[2]=dst|(m<<16); w[3]=k|(n<<16);
    }
};
struct Program {
    std::vector<Instruction> code;
    void enqueue(const Instruction& cmd) {
        require(code.size()<256,"instruction memory full");code.push_back(cmd);
    }
    void gemm(unsigned a,unsigned b,unsigned dst,unsigned m,unsigned k,unsigned n,
              unsigned flags=0,unsigned wait=0,unsigned signal=0) {
        enqueue(Instruction(GEMM,a,b,dst,m,k,n,flags,wait,signal));
    }
    void vec(unsigned op,unsigned a,unsigned b,unsigned d,unsigned m,unsigned n,
             unsigned wait=0,unsigned signal=0) {
        enqueue(Instruction(op,a,b,d,m,1,n,0,wait,signal));
    }
    void halt(){enqueue(Instruction(HALT,0,0,0,0,0,0));}
};
// Functional execution in program order is equivalent to the hardware's
// disjoint-bank issue. Timing is intentionally outside this model.
class Simulator {
    std::vector<int> mem;
    std::vector<unsigned char> defined;
    int read(unsigned a) const {
        require(a<65536 && defined[a],"uninitialized device read");return mem[a];
    }
    static int64_t shift(int64_t x){return x>=0?x/256:-((-x+255)/256);}
    static int sat(int64_t x){return x>32767?32767:x< -32768?-32768:int(x);}
    static bool over(unsigned a,unsigned count){return (a&8191)+count>8192;}
public:
    unsigned issued,macs,elements,events,pc;
    Simulator():mem(65536),defined(65536){}
    void upload(unsigned a,int value){
        require(a<65536 && value>=-32768 && value<=32767,"invalid upload");
        mem[a]=value;defined[a]=1;
    }
    int download(unsigned a)const{return read(a);}
    int run(const Program &p) {
        issued=macs=elements=events=0;
        for(pc=0;pc<p.code.size();++pc){
            const uint32_t *w=p.code[pc].w;
            unsigned op=w[0]&255,flags=(w[0]>>8)&255,wait=(w[0]>>16)&255,signal=w[0]>>24;
            unsigned a=w[1]&65535,b=w[1]>>16,d=w[2]&65535,m=w[2]>>16,k=w[3]&65535,n=w[3]>>16;
            bool mat=op==GEMM, binary=mat||op==ADD||op==SUB||op==MUL||op==RELU_GRAD;
            if(op==HALT)return 0;
            if(op<1||op>9)return 1;
            if(!m||!k||!n||m>255||k>255||n>255||flags>3||(!mat&&(flags||k!=1)))return 2;
            if(over(a,mat?m*k:m*n)||(binary&&over(b,mat?k*n:m*n))||over(d,op==SUM?1:m*n))return 3;
            if(a/8192==d/8192 || (binary&&(b/8192==a/8192||b/8192==d/8192)))return 4;
            if((wait&~events)||(signal&events))return 5;
            if(mat){
                for(unsigned i=0;i<m;i++)for(unsigned j=0;j<n;j++){
                    int64_t acc=0;
                    for(unsigned t=0;t<k;t++){
                        int x=read(a+((flags&1)?t*m+i:i*k+t));
                        int y=read(b+((flags&2)?j*k+t:t*n+j));
                        acc+=int64_t(x)*y;
                    }
                    upload(d+i*n+j,sat(shift(acc)));
                }
                macs+=m*k*n;
            }else{
                int64_t sum=0;
                for(unsigned i=0;i<m*n;i++){
                    int x=read(a+i),y=binary?read(b+i):signed16(b);
                    int64_t v=x;
                    switch(op){
                    case ADD:v=x+y;break;
                    case SUB:v=x-y;break;
                    case MUL:case SCALE:v=shift(int64_t(x)*y);break;
                    case RELU:v=x>0?x:0;break;
                    case RELU_GRAD:v=x>0?y:0;break;
                    case SUM:sum+=x;continue;
                    }
                    upload(d+i,sat(v));
                }
                if(op==SUM)upload(d,sat(sum));
                elements+=m*n;
            }
            ++issued;events|=signal;
            if(pc==255)return 6;
        }
        throw std::runtime_error("missing HALT");
    }
};
}
#endif
