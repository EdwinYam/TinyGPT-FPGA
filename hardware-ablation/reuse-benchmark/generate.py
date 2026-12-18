from pathlib import Path
import shutil,sys,hashlib
here=Path(__file__).resolve().parent
root=here.parent
src=root/'mac-benchmark'
def activation(t):
    return hashlib.shake_256(f'V2 activation {t}'.encode()).digest(128)
def build(n,tag):
    dst=root/'build'/tag
    dst.mkdir()
    for ext in ('qsf','qpf','sdc'):
        shutil.copy2(src/('bench.'+ext),dst)
    s=(src/'bench.sv').read_text()
    s=s.replace('module bench(',f'module bench #(parameter integer N={n})(')
    s=s.replace(',mode_sync=0','').replace(', wide=mode_sync[2]','').replace(' mode_sync<={mode_sync[1:0],ack};','').replace('wide || upper','upper')
    s=s.replace('wire toggle;',"""wire [2:0] controls;
wire toggle=controls[0];
wire [1:0] probe_token=controls[2:1];
localparam logic [3:0] TOKEN_COUNT=N;""")
    s=s.replace('sums[0:7]','sums[0:4*N-1]').replace('product[0:7]','product[0:4*N-1]')
    rom='// Independent 128-byte activation vectors. Four signed bytes per token per issue.\n'
    rom+='logic [31:0] act[0:N-1];\n'
    for t in range(n):
        rom+='always_ff @(posedge CLOCK_50) begin\n case ({ri[3:0],upper})\n'
        for i in range(32):
            value=int.from_bytes(activation(t)[4*i:4*i+4],'little')
            rom+=f"  5'd{i}: act[{t}]<=32'h{value:08x};\n"
        rom+=' endcase\nend\n'
    s=s.replace('logic [6:0] base=0;',rom).replace(" base<={ri[3:0],upper,2'b00};",'')
    s=s[:s.index(' for(integer j=0;')]+""" // Four shared weights feed N independent dot products.
 for(integer t=0;t<N;t++) begin
  for(integer j=0;j<4;j++) begin
   product[4*t+j]<=$signed(selected[j*8+:8]) * $signed(act[t][j*8+:8]);
   if(!run) sums[4*t+j]<=0;
   else if(v2) sums[4*t+j]<=sums[4*t+j]+32'($signed(product[4*t+j]));
  end
 end
"""+s[s.index(' if(!run) begin'):]
    s=s.replace('probe_width(504),.source_width(1)','probe_width(376),.source_width(3)').replace("8'hca,9'b0","8'hca,TOKEN_COUNT,probe_token,3'b0")
    s=s.replace(','.join(f'sums[{j}]' for j in range(8)),','.join(f'sums[4*probe_token+{j}]' for j in range(4))).replace('.source(toggle)','.source(controls)')
    (dst/'bench.sv').write_text(s)
if __name__=='__main__':
    build(int(sys.argv[1]),sys.argv[2])
