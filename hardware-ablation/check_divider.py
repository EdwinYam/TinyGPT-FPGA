"""Run standalone RTL differential checks on the attention divider domain."""
import random
from evaluate import command, VSIM, project, require, HERE, digest, write_json


def check(out, base, candidate):
    out.mkdir()
    old, new = [project(n)/"rtl/attention_divider.sv" for n in (base,candidate)]
    (out/"ref.sv").write_text(old.read_text().replace("module attention_divider", "module old_divider"))
    (out/"new.sv").write_text(new.read_text())
    rng = random.Random(535)
    cases = []
    for d in [1,2,3,16384,65535,1048576,4194240,4194303]:
        limit = d << 23
        for n in [0,1,-1,d-1,d,d+1,limit-d,limit-d-1,-limit,-limit+1,-d-1,-d,-d+1]:
            cases.append((n,d))
    for _ in range(10000):
        d = rng.randrange(1,1<<22)
        cases.append((rng.randint(-(d<<23),d*((1<<23)-1)),d))
    with (out/"cases.txt").open("w") as f:
        for n,d in cases:
            q = (abs(n)//d)*(-1 if n<0 else 1)
            f.write(f"{n} {d} {q}\n")
    (out/"tb.sv").write_text("""module tb;
    bit clk,reset,start,passed;
    logic signed [47:0] num;
    logic [21:0] den;
    wire r1,r2;
    wire signed [31:0] q1,q2;
    integer file,expected,count;
    old_divider ref1(clk,reset,start,num,den,r1,q1);
    attention_divider dut(clk,reset,start,num,den,r2,q2);
    always #5 clk = !clk;
    initial begin
        reset=1; @(negedge clk); reset=0;
        file=$fopen("cases.txt","r"); count=0;
        while ($fscanf(file,"%d %d %d",num,den,expected)==3) begin
            start=1; @(negedge clk); start=0;
            for(integer i=1;i<=24;i++) begin
                @(negedge clk);
                if(r1 !== (i==24) || r2 !== (i==12)) $fatal(1,"ready mismatch");
                if((i==12 && q2 !== expected) || (i==24 && q1 !== expected))
                    $fatal(1,"mismatch %d %d %d %d %d",num,den,expected,q1,q2);
            end
            count++;
        end
        $display("DIV_PASS %0d",count); passed=1; $finish;
    end
endmodule
""")
    (out/"test.do").write_text("""onerror {quit -force -code 1}
vlib work
vlog -sv ref.sv new.sv tb.sv
vsim -onfinish stop -voptargs=+acc work.tb
run -all
if {[examine -radix unsigned /tb/passed] ne "1"} {quit -force -code 1}
quit -force -code 0
""")
    (out/"logs").mkdir()
    log = out/"logs/divider.log"
    command([VSIM,"-c","-do","test.do"],out,log)
    require(f"DIV_PASS {len(cases)}" in log.read_text(), "Missing cases")
    write_json(out/"result.json",dict(seed=535, passed=len(cases), baseline=digest(old),candidate=digest(new)))


if __name__ == "__main__":
    check(HERE/"runs"/"divider-boundary-1215","gelu_stream","stream_div12")
