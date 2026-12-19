#include "../../xpu0/runtime/runtime.hpp"
#include <iostream>
#include <vector>
#include <sstream>
using namespace std;
using namespace xpu;

struct Slot {
    unsigned addr,size;
    bool input;
};

struct Resident {
    Runtime allocator;
    Simulator sim;
    Program train,infer;
    vector<Slot> slots;

    unsigned alloc(unsigned bank,unsigned count){
        return allocator.deviceAddress(allocator.xpuMalloc(count*2,bank));
    }
    void row(Program &p){
        int op,bank,m,k,n,flags,a,b,q;
        require(bool(cin>>op>>bank>>m>>k>>n>>flags>>a>>b>>q),"row");
        require(bank>=0 && bank<8 && op>=0 && op<=9 && m>0 && m<=255 &&
                k>0 && k<=255 && n>0 && n<=255 && flags>=0 && flags<=3,"operand");
        unsigned count=op==SUM?1:m*n;
        Slot s={alloc(bank,count),count,op==0};
        if(op){
            const Slot& lhs=slots.at(a);
            require(lhs.size==unsigned(m*(op==GEMM?k:n)),"LHS");
            const bool binary=op<=4 || op==RELU_GRAD;
            unsigned rhs=op==SCALE?uint16_t(q):0;
            if(binary){
                const Slot& r=slots.at(b);
                require(r.size==unsigned(n*(op==GEMM?k:m)),"RHS");
                rhs=r.addr;
                require(lhs.addr/8192!=rhs/8192 && rhs/8192!=unsigned(bank),"alias");
            }
            require(lhs.addr/8192!=unsigned(bank),"destination alias");
            if(op==GEMM)p.gemm(lhs.addr,rhs,s.addr,m,k,n,flags);
            else p.vec(op,lhs.addr,rhs,s.addr,m,n);
        }
        slots.push_back(s);
    }
    void commit(unsigned old,unsigned updated,unsigned m,unsigned n){
        const Slot &dst=slots.at(old),&src=slots.at(updated);
        require(dst.input && !src.input && dst.size==src.size && dst.size==m*n,"parameter");
        unsigned addr=src.addr;
        if(addr/8192==dst.addr/8192){
            unsigned tmp=65536;
            for(unsigned bank=0;bank<8;bank++)if(bank!=dst.addr/8192){
                try{tmp=alloc(bank,dst.size);break;}catch(const runtime_error&){}
            }
            require(tmp!=65536,"update staging");
            train.vec(COPY,addr,0,tmp,m,n);
            addr=tmp;
        }
        train.vec(COPY,addr,0,dst.addr,m,n);
    }
    void compile(){
        unsigned count,split,weights;
        require(bool(cin>>count>>split>>weights) && count<=1024 && split<=count,"header");
        for(unsigned i=0;i<split;i++)row(train);
        for(unsigned i=0;i<weights;i++){
            unsigned a,b,m,n;
            require(bool(cin>>a>>b>>m>>n),"update");
            commit(a,b,m,n);
        }
        for(unsigned i=split;i<count;i++)row(infer);
        for(size_t i=0;i<infer.code.size();i++)train.enqueue(infer.code[i]);
        train.halt();infer.halt();
        cout<<"LAYOUT";
        for(size_t i=0;i<slots.size();i++)cout<<" "<<slots[i].addr;
        cout<<"\n";
        emit(train);emit(infer);
    }
    static void emit(const Program& p){
        cout<<"CODE";
        for(size_t i=0;i<p.code.size();i++)for(unsigned j=0;j<4;j++)cout<<" "<<p.code[i].w[j];
        cout<<endl;
    }
    void run(bool cpu){
        int mode;unsigned loads,reads;
        require(bool(cin>>mode>>loads>>reads),"request");
        Program &p=mode?train:infer;
        for(unsigned i=0;i<loads;i++){
            unsigned idx;cin>>idx;
            const Slot &s=slots.at(idx);require(s.input,"upload");
            for(unsigned j=0;j<s.size;j++){
                int x;require(bool(cin>>x) && x>=-32768 && x<=32767,"data");
                if(cpu)sim.upload(s.addr+j,x);
            }
        }
        ostringstream reply;
        if(cpu){
            int err=sim.run(p);
            require(!err,"simulator fault");
            reply<<"OK 0 "<<(sim.pc<<16)<<" 0 "<<sim.issued<<" "<<sim.macs<<" "<<sim.elements<<" 0 0 "<<sim.events<<" 0";
        }else reply<<"GO "<<p.code.size()-1;
        for(unsigned i=0;i<reads;i++){
            unsigned idx;require(bool(cin>>idx),"read");
            const Slot &s=slots.at(idx);
            if(cpu)for(unsigned j=0;j<s.size;j++)reply<<" "<<sim.download(s.addr+j);
            else reply<<" "<<s.addr<<" "<<s.size;
        }
        cout<<reply.str()<<endl;
    }
};
int main(int argc,char **argv){
    try{
        require(argc==2,"device");
        bool cpu=string(argv[1])=="cpu";
        Resident r;string cmd;
        cout<<"READY"<<endl;
        while(cin>>cmd){
            if(cmd=="QUIT")break;
            if(cmd=="BUILD"){require(r.slots.empty(),"one graph per session");r.compile();}
            else if(cmd=="RUN"){require(!r.slots.empty(),"compile before run");r.run(cpu);}
            else throw runtime_error("command");
        }
    }catch(const exception& e){cout<<"ERROR "<<e.what()<<endl;return 1;}
}
