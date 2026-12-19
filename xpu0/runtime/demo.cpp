#include "runtime.hpp"
#include <iostream>
#include <iomanip>
#include <vector>
using namespace xpu;
using namespace std;
typedef vector<int16_t> Values;
static void download(Runtime& r,Buffer b,int n,Values& all){
    Values out(n);r.xpuMemcpy(&out[0],b,n*2);
    all.insert(all.end(),out.begin(),out.end());
}
static void report(string name,Profile p){
    cout<<name<<" cycles="<<p.cycles<<" commands="<<p.instructions
        <<" MAC="<<p.macs<<" vector="<<p.elements<<" events="<<p.events
        <<" parallel="<<p.parallel<<endl;
}
static Values example(Backend backend,bool parallel,Profile &profile){
    Runtime r(backend);
    Buffer a=r.xpuMalloc(1024),b=r.xpuMalloc(1024),c=r.xpuMalloc(512);
    Buffer x=r.xpuMalloc(2048),y=r.xpuMalloc(2048),z=r.xpuMalloc(2048),d=r.xpuMalloc(512);
    int16_t data[1024];
    for(int i=0;i<1024;i++)data[i]=(i*37%511)-255;
    r.xpuMemcpy(a,data,1024);r.xpuMemcpy(b,data+13,1024);
    r.xpuMemcpy(x,data,2048);r.xpuMemcpy(y,data,2048);
    unsigned other=parallel?1:0;
    r.xpuGemm(a,b,c,16,32,16,NORMAL,0);
    unsigned left=r.xpuRecordEvent(0);
    r.xpuVector(MUL,x,y,z,32,32,other);
    unsigned right=r.xpuRecordEvent(other);
    r.xpuWaitEvent(2,left);r.xpuWaitEvent(2,right);
    r.xpuVector(ADD,c,z,d,16,16,2);
    r.xpuSynchronize();
    profile=r.profile();
    require(profile.events==3 && profile.instructions==3 && profile.macs==8192 && profile.elements==1280,"metrics");
    if(backend==DE1_SOC)require(profile.parallel==(parallel?1024u:0u),"issue count");
    Values out;
    download(r,c,256,out);download(r,z,1024,out);download(r,d,256,out);
    return out;
}
static double loss(const Values& values,int start,const int16_t* t){
    double sum=0;for(int j=0;j<8;j++){double e=(values[start+j]-t[j])/256.0;sum+=e*e;}
    return sum/2;
}
static Values train(Backend backend){
    Runtime r(backend);
    const int16_t x0[]={256,0,128, 0,256,128, 256,256,0, -256,128,256};
    const int16_t w0[]={128,-64,64,128,-32,64};
    const int16_t target[]={256,0,0,256,256,256,0,128};
    Buffer x=r.xpuMalloc(sizeof(x0),0),w=r.xpuMalloc(sizeof(w0),1);
    Buffer z=r.xpuMalloc(16,2),y=r.xpuMalloc(16,3),t=r.xpuMalloc(16,4);
    Buffer err=r.xpuMalloc(16,5),dz=r.xpuMalloc(16,6),dw=r.xpuMalloc(12,7);
    Buffer dx=r.xpuMalloc(24,2),step=r.xpuMalloc(12,3),next=r.xpuMalloc(12,4);
    Buffer updated=r.xpuMalloc(16,1),pred=r.xpuMalloc(16,3);
    r.xpuMemcpy(x,x0,sizeof(x0));r.xpuMemcpy(w,w0,sizeof(w0));r.xpuMemcpy(t,target,sizeof(target));
    r.xpuGemm(x,w,z,4,3,2);
    r.xpuRelu(z,y,4,2);
    r.xpuVector(SUB,y,t,err,4,2);
    r.xpuVector(RELU_GRAD,z,err,dz,4,2);
    r.xpuGemm(x,dz,dw,3,4,2,TRANS_A);
    r.xpuGemm(dz,w,dx,4,2,3,TRANS_B);
    r.xpuScale(dw,32,step,3,2,1);
    r.xpuVector(SUB,w,step,next,3,2);
    r.xpuGemm(x,next,updated,4,3,2);
    r.xpuRelu(updated,pred,4,2);
    Values all;
    download(r,z,8,all); // first device-to-host copy drains the command buffer
    download(r,y,8,all);download(r,dz,8,all);download(r,dw,6,all);
    download(r,dx,12,all);download(r,next,6,all);download(r,pred,8,all);
    require(all.size()==56 && loss(all,48,target)<loss(all,8,target),"training");
    report(backend==CPU?"CPU train":"train",r.profile());
    cout<<setprecision(10)<<"loss "<<loss(all,8,target)<<" -> "<<loss(all,48,target)<<endl;
    // Reuse the updated weights after synchronization without a host upload.
    r.xpuGemm(x,next,updated,4,3,2);r.xpuRelu(updated,pred,4,2);
    Values again;download(r,pred,8,again);
    require(again==Values(all.begin()+48,all.end()),"buffer reuse");
    report(backend==CPU?"CPU inference":"inference",r.profile());
    return all;
}
#define REJECT(expr) do {bool caught=false;try {expr;}catch(const runtime_error&){caught=true;}require(caught,#expr);++tests;}while(0)
static void negativeTests(){
    int tests=0;Runtime r;
    Buffer a=r.xpuMalloc(8,1),b=r.xpuMalloc(8,1),c=r.xpuMalloc(8,2);
    int16_t v[4]={256,-256,0,512};
    REJECT(r.xpuMalloc(1));REJECT(r.xpuMalloc(0));REJECT(r.xpuMalloc(16384,1));
    REJECT(r.xpuMemcpy(a,v,10));REJECT(r.xpuMemcpy(v,c,2));
    r.xpuMemcpy(a,v,8);REJECT(r.xpuRelu(a,b,1,4));REJECT(r.xpuRelu(a,c,1,5));
    REJECT(r.xpuWaitEvent(0,1));REJECT(r.xpuRecordEvent(0));
    r.xpuRelu(a,c,1,4);r.cancel();REJECT(r.xpuMemcpy(v,c,8));
    r.xpuFree(a);REJECT(r.xpuFree(a));
    Buffer reuse=r.xpuMalloc(8,1);require(r.deviceAddress(reuse)==8192,"reuse");
    REJECT(r.xpuMemcpy(v,reuse,8));REJECT(r.xpuMemcpy(v,a,8));
    r.xpuMemcpy(reuse,v,8);
    r.xpuRelu(reuse,c,1,4);unsigned stale=r.xpuRecordEvent(0);r.cancel();
    r.xpuRelu(reuse,c,1,4);r.xpuRecordEvent(0);REJECT(r.xpuWaitEvent(0,stale));r.cancel();
    for(int i=0;i<8;i++){r.xpuRelu(reuse,c,1,4);r.xpuRecordEvent(0);}
    r.xpuRelu(reuse,c,1,4);REJECT(r.xpuRecordEvent(0));r.cancel();
    for(int i=0;i<255;i++)r.xpuRelu(reuse,c,1,4);
    REJECT(r.xpuRelu(reuse,c,1,4));r.xpuSynchronize();
    r.xpuMemcpy(v,c,8);require(v[0]==256&&v[1]==0&&v[3]==512,"readback");
    cout<<"PASS "<<tests<<" host rejections, allocator reuse, cancel and queue boundary"<<endl;
}
int main(int argc,char**argv){
 try{
    negativeTests();Profile p,q;
    Values a=example(CPU,false,p),b=example(CPU,true,q),c=train(CPU);
    require(a==b,"CPU scheduling mismatch");
    if(argc==2 && string(argv[1])=="--board"){
        Values x=example(DE1_SOC,false,p);report("serial",p);
        Values y=example(DE1_SOC,true,q);report("overlap",q);
        require(a==x&&b==y&&q.cycles<p.cycles,"board scheduler mismatch");
        Values z=train(DE1_SOC);require(c==z,"board training mismatch");
        ofstream result("build/train.csv");result<<"index,raw\n";
        for(unsigned i=0;i<z.size();i++)result<<i<<","<<z[i]<<"\n";
        cout<<"PASS 3128 board/CPU words plus 8 repeated inference outputs"<<endl;
    }else require(argc==1,"usage: demo [--board]");
    return 0;
 }catch(const exception& e){cerr<<"FAIL "<<e.what()<<endl;return 1;}
}

