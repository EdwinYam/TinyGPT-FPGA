#include "xpu.hpp"
#include <iostream>
using namespace std;
using namespace xpu;
struct Job:Program {
    ofstream f;
    Job(const char *name):f(name){require(bool(f),"image path");}
    void load(unsigned p,int n,const int *x){
        f<<"L "<<p<<" "<<n;
        for(int i=0;i<n;i++)f<<" "<<x[i];
        f<<"\n";
    }
    void pattern(unsigned p,int n,int seed){
        vector<int> v(n);for(int i=0;i<n;i++)v[i]=((i*i*7+i*seed+seed*79)%765)-382;
        load(p,n,&v[0]);
    }
    void read(unsigned p,int n){f<<"R "<<p<<" "<<n<<"\n";}
    void finish(int err=0){
        if(code.size()<256)halt();
        for(size_t i=0;i<code.size();i++){
            f<<"I";
            for(int j=0;j<4;j++)f<<" "<<code[i].w[j];
            f<<"\n";
        }
        f<<"E "<<err<<"\n";
    }
};
void parallel(bool serial){
    Job j(serial?"serial.xpu":"overlap.xpu");
    j.pattern(ptr(0,17),512,33); j.pattern(ptr(1,9),512,17);
    j.pattern(ptr(3),1024,103);j.pattern(ptr(4),1024,77);
    j.gemm(ptr(0,17),ptr(1,9),ptr(2),16,32,16,NORMAL,0,1);
    j.vec(MUL,ptr(3),ptr(4),ptr(5),32,32,serial?1:0,2);
    j.vec(ADD,ptr(2),ptr(5),ptr(6),16,16,3,4);
    j.read(ptr(2),256);j.read(ptr(5),1024);j.read(ptr(6),256);j.finish();
}
int main(){
 parallel(false);parallel(true);
 {
    Job j("train.xpu");
    const int x[]={256,0,128, 0,256,128, 256,256,0, -256,128,256};
    const int w[]={128,-64,64,128,-32,64};
    const int target[]={256,0,0,256,256,256,0,128};
    j.load(ptr(0),12,x);j.load(ptr(1),6,w);j.load(ptr(4),8,target);
    j.gemm(ptr(0),ptr(1),ptr(2),4,3,2);
    j.vec(RELU,ptr(2),0,ptr(3),4,2);
    j.vec(SUB,ptr(3),ptr(4),ptr(5),4,2);
    j.vec(RELU_GRAD,ptr(2),ptr(5),ptr(6),4,2);
    j.gemm(ptr(0),ptr(6),ptr(7),3,4,2,TRANS_A);
    j.gemm(ptr(6),ptr(1),ptr(2,64),4,2,3,TRANS_B);
    j.vec(SCALE,ptr(7),32,ptr(3,64),3,2);
    j.vec(SUB,ptr(1),ptr(3,64),ptr(4,64),3,2);
    j.gemm(ptr(0),ptr(4,64),ptr(1,64),4,3,2);
    j.vec(RELU,ptr(1,64),0,ptr(3,128),4,2);
    j.read(ptr(2),8);j.read(ptr(3),8);j.read(ptr(6),8);j.read(ptr(7),6);
    j.read(ptr(2,64),12);j.read(ptr(4,64),6);j.read(ptr(3,128),8);j.finish();
 }
 {
    Job j("edge.xpu");
    const int x[]={32767,-32768,127,-11,0,1,-1};
    const int y[]={32767,-32768,-33,100,-32768,32767,256};
    j.load(ptr(0,8185),7,x);j.load(ptr(1),7,y);
    j.vec(ADD,ptr(0,8185),ptr(1),ptr(2),1,7);
    j.vec(MUL,ptr(0,8185),ptr(1),ptr(3),1,7);
    j.vec(SUM,ptr(2),0,ptr(4),1,7);
    j.vec(COPY,ptr(3),0,ptr(5),1,7);
    j.vec(SCALE,ptr(5),65503,ptr(6),1,7);
    j.gemm(ptr(0,8185),ptr(1),ptr(7),1,7,1);
    for(int i=2;i<8;i++)j.read(ptr(i),i==4||i==7?1:7);
    j.finish();
 }
 {
    Job j("transpose.xpu");j.pattern(ptr(0),15,43);j.pattern(ptr(1),35,129);
    j.gemm(ptr(0),ptr(1),ptr(2),3,5,7,3);
    j.gemm(ptr(0),ptr(1),ptr(3),5,3,1);
    j.gemm(ptr(0),ptr(1),ptr(4),3,1,4);
    j.read(ptr(2),21);j.read(ptr(3),5);j.read(ptr(4),12);j.finish();
 }
 for(int e=1;e<=6;e++){
    string path="fault0.xpu";path[5]=char('0'+e);Job j(path.c_str());
    if(e==6){
        j.pattern(ptr(0),1,7);
        for(int i=0;i<256;i++)j.vec(COPY,ptr(0),0,ptr(1),1,1);
        j.read(ptr(1),1);
    }else j.vec(e==1?99:ADD,e==3?8191:0,ptr(1),e==4?0:ptr(2),e==2?0:1,2,e==5?1:0);
    j.finish(e);
 }
}
