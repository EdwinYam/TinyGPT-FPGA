#include "../xpu0/runtime/runtime.hpp"
#include <iostream>
#include <iomanip>
#include <fstream>
#include <string>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif
using namespace std;
using namespace xpu;
static double now_us(){
#ifdef _WIN32
    LARGE_INTEGER t,h; QueryPerformanceFrequency(&h);QueryPerformanceCounter(&t);
    return 1e6*double(t.QuadPart)/double(h.QuadPart);
#else
    timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return 1e6*t.tv_sec+t.tv_nsec/1000.0;
#endif
}
struct Row {
    int op,bank,m,k,n,flags,a,b,q;
    vector<int16_t> values;
    Buffer buf;
    int size() const {return op==SUM?1:m*n;}
};
int main(int argc,char**argv){
 try{
    require(argc==2 && (string(argv[1])=="cpu" || string(argv[1])=="xpu"),"backend");
    Runtime dev(string(argv[1])=="cpu"?CPU:DE1_SOC);
    ifstream input("graph.txt");
    int count;require(bool(input>>count)&&count>0&&count<=1024,"graph length");
    vector<Row> r(count);
    // Allocate and stage every leaf before recording the first command.
    for(int i=0;i<count;i++){
        Row& t=r[i];
        require(bool(input>>t.op>>t.bank>>t.m>>t.k>>t.n>>t.flags>>t.a>>t.b>>t.q),"graph format");
        require(t.m>0&&t.m<=255&&t.k>0&&t.k<=255&&t.n>0&&t.n<=255&&
                t.bank>=0&&t.bank<8&&t.op>=0&&t.op<=9&&t.q>=-32768&&t.q<=32767,"graph range");
        t.buf=dev.xpuMalloc(t.size()*2,t.bank);
        t.values.resize(t.size());
        if(!t.op){
            for(int j=0;j<t.size();j++)require(bool(input>>t.values[j]),"leaf data");
            dev.xpuMemcpy(t.buf,&t.values[0],t.size()*2);
        }
    }
    for(int i=0;i<count;i++){
        Row& t=r[i];if(!t.op)continue;
        require(t.a>=0 && t.a<i && t.b>=-1 && t.b<i,"topological order");
        Buffer a=r[t.a].buf,b=t.b<0?Buffer():r[t.b].buf;
        // In-order dispatch and whole-bank leases order every data hazard.
        if(t.op==GEMM)dev.xpuGemm(a,b,t.buf,t.m,t.k,t.n,t.flags,0);
        else if(t.op==SCALE)dev.xpuScale(a,t.q,t.buf,t.m,t.n,1);
        else dev.xpuVector(Opcode(t.op),a,b,t.buf,t.m,t.n,1);
    }
    const double start=now_us();
    dev.xpuSynchronize();
    const double elapsed=now_us()-start;
    Profile p=dev.profile();
    ofstream out("result.txt");
    out<<setprecision(15)<<elapsed<<" "<<p.cycles<<" "<<p.instructions<<" "<<p.macs
       <<" "<<p.elements<<" "<<p.busyOverlap<<" "<<p.stalls<<" "<<p.parallel<<"\n";
    for(int i=0;i<count;i++){
        Row& t=r[i];if(!t.op)continue;
        dev.xpuMemcpy(&t.values[0],t.buf,t.size()*2);
        out<<i;
        for(int j=0;j<t.size();j++)out<<" "<<t.values[j];
        out<<"\n";
    }
    out.close();require(bool(out),"response");
    return 0;
 }catch(const exception& e){cerr<<"RUNTIME ERROR "<<e.what()<<endl;return 1;}
}
