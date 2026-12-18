from factory import RUNS
from evaluate import snapshot,project,prepare_sim,simulate,write_json
name="s261215163527833036_0_v4"
out=RUNS/"debug-v4-partial"
out.mkdir()
build=out/"snapshot"
logs=out/"logs"
logs.mkdir()
write_json(out/"manifest.json",snapshot(project(name),build))
tb=build/"tinygpt_eval_tb.sv"
tb.write_text(tb.read_text().replace("endmodule",'''always @(posedge clk)
    if (dut.state.name()=="V_ADD" && dut.last_position==4 && dut.key_position==4 && dut.lane_index==0)
        $display("TAIL bank1_value=%h weight=%h product=%h next=%h",dut.v_word_1,dut.v_weight_1,dut.v_mul_1,dut.v_s2+dut.v_c2);
endmodule'''))
prepare_sim(build,logs)
try:
    simulate(build,logs,"tail",True)
except RuntimeError:
    print([l for l in (logs/"tail.log").read_text().splitlines() if "TAIL " in l or "Fatal" in l])
