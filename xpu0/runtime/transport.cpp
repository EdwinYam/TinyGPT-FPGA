#include "runtime.hpp"
#ifdef _WIN32
#include <process.h>
#endif
namespace xpu {
void Runtime::hardware(const Program& p){
#ifdef _WIN32
    // A single transaction per synchronize. Re-upload all initialized ranges
    // so a new launch never relies on previous SRAM contents.
    std::ofstream f("build/input.txt");
    require(bool(f),"run in runtime/ with build/ present");
    f<<"W 4096";
    for(size_t i=0;i<p.code.size();i++)for(int j=0;j<4;j++)f<<" "<<p.code[i].w[j];
    f<<"\n";
    for(int pass=0;pass<2;pass++){
        const std::vector<unsigned char>& bitmap=pass?dirty:valid;
        if(pass)f<<"GO\n";
        for(unsigned i=0;i<65536;){
            if(!bitmap[i]){++i;continue;}
            unsigned start=i;while(i<65536 && bitmap[i] && i-start<128)++i;
            f<<(pass?"R ":"W ")<<262144+4*start;
            if(pass)f<<" "<<i-start;
            else for(unsigned j=start;j<i;j++)f<<" "<<uint16_t(memory[j]);
            f<<"\n";
        }
    }
    f.close();require(bool(f),"transaction write");
    std::ofstream blank("build/output.txt");blank.close();require(bool(blank),"response reset");
    const char *tool="C:/intelFPGA_lite/20.1/quartus/sopc_builder/bin/system-console.exe";
    require(_spawnl(_P_WAIT,tool,tool,"--script=board.tcl",(char*)0)==0,"System Console failed");
    std::ifstream r("build/output.txt");
    Profile measured;unsigned status;
    require(bool(r>>status>>measured.cycles>>measured.instructions>>measured.macs
        >>measured.elements>>measured.busyOverlap>>measured.stalls>>measured.events>>measured.parallel),
        "missing FPGA response");
    require(!(status&0xffff) && measured.instructions+1==p.code.size() &&
        (status>>16)==measured.instructions,"hardware error or wrong PC");
    std::vector<int16_t> next(memory);
    for(unsigned i=0;i<65536;i++)if(dirty[i]){
        unsigned addr,value;
        require(bool(r>>addr>>value) && addr==i && value<65536,"invalid readback");
        next[i]=int16_t(signed16(value));
    }
    std::string end;r>>end;require(end=="COMPLETE","incomplete capture");
    memory.swap(next);stats=measured;
#else
    (void)p;throw std::runtime_error("DE1-SoC transport needs Quartus on Windows");
#endif
}
}
