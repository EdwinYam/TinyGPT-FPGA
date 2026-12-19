#include "xpu.hpp"
#include <iostream>
using namespace xpu;
using namespace std;
// One program per input. Emit the same bus transaction stream for RTL and JTAG.
int main(int argc,char**argv) {
 try{
    require(argc==3,"usage: sim file.xpu file.bus");
    ifstream f(argv[1]);ofstream bus(argv[2]);
    require(f && bus,"cannot open input/output");
    Simulator sim;Program pr;
    string op; unsigned a,n,expected=0;
    vector<unsigned> reads;
    while(f>>op){
        if(op=="L"||op=="R"){
            f>>a>>n;require(f && a<65536 && n>0 && n<=8192-(a&8191),"host range");
            for(unsigned i=0;i<n;i++){
                if(op=="L"){
                    int x; f>>x;require(bool(f),"load data"); sim.upload(a+i,x);
                    bus<<"0 "<<262144+4*(a+i)<<" "<<(x&65535)<<"\n";
                }else reads.push_back(a+i);
            }
        }else if(op=="I"){
            Instruction ins;
            for(int j=0;j<4;j++){
                f>>ins.w[j];require(bool(f),"instruction data");
                bus<<"0 "<<4096+16*pr.code.size()+4*j<<" "<<ins.w[j]<<"\n";
            }
            pr.enqueue(ins);
        }else if(op=="E"){f>>expected;require(bool(f),"expected error");}
        else throw runtime_error("bad image record");
    }
    int err=sim.run(pr);
    require(unsigned(err)==expected,"unexpected device error");
    bus<<"1 0 1\n";
    bus<<"2 4 "<<((sim.pc<<16)|(err<<8))<<"\n";
    bus<<"2 12 "<<sim.issued<<"\n2 16 "<<sim.macs<<"\n2 20 "<<sim.elements<<"\n2 32 "<<sim.events<<"\n";
    for(size_t i=0;i<reads.size();i++)
        bus<<"2 "<<262144+4*reads[i]<<" "<<(sim.download(reads[i])&65535)<<"\n";
    cout<<argv[1]<<" outputs="<<reads.size()<<" macs="<<sim.macs<<" error="<<err<<"\n";
    return 0;
 }catch(const exception &e){cerr<<e.what()<<endl;return 1;}
}
