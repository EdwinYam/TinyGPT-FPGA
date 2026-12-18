from pathlib import Path
def get(p):return Path(p).read_text()
def put(p,s):Path(p).write_text(s)
put('fast8.qpf',get('seq8.qpf').replace('seq8','fast8'))
put('fast8.qsf',get('seq8.qsf').replace('seqdec.sv','fastdec.sv'))
ops=get('seqprog.hex').splitlines()
offset=0
for i in [7,8,9,26,32,33,37]:
 n=int(ops[i][-4:],16)*int(ops[i][2:6],16)//16*33
 ops[i]=ops[i][:14]+f'{offset:06X}'+ops[i][20:]
 offset+=(n+15)&~15
ops[34]=ops[34][:14]+'000E00'+ops[34][20:]
head=51200+24*offset
size=(head+37*59136+5552)*32
print(offset,head,size)
put('fastprog.hex','\n'.join(ops)+'\n')
put('fastmap.hex',''.join(f'{51200+i*offset:012X}\n' for i in range(24))+'000000000000\n'*8)
d=get('seqdec.sv').replace('seqprog','fastprog').replace('seqmap','fastmap').replace('53383031','46383031').replace('6357248',str(head)).replace('60928','59136').replace('5712','5552').replace('13328','12944').replace('1904','1856').replace('3808','1856').replace('26656','12944').replace('72352','70224')
d=d.replace('pc==9 || pc==26','0').replace('logic [4:0] beat','logic [5:0] beat').replace('beat==16','beat==32').replace('if(state==MAT)begin','if(state==MAT && (!padded || got<limit-8))begin')
d=d.replace('logic upper;',"""logic upper;
 wire padded;""").replace('assign wide=0;','assign wide=0; assign padded=pc==7||pc==8||pc==9||pc==26||(pc==46&&chunk==37);')
d=d.replace('scale<=scales[31:0];scales<=scales>>32;',"""scale<={5'd8,(27'(scales[11:0])<<scales[15:12])};scales<=scales>>16;""").replace("27'(scales[11:0])","{15'b0,scales[11:0]}")
d=d.replace('6:pc<=9;','').replace('54:pc<=5;', '54:pc<=5;6:pc<=position==0?8:7;')
d=d.replace('34:pc<=53;53:pc<=35;', '34:pc<=35;').replace('if(op==2 || pc==10','if(op==2 || op==12 || pc==10')
d=d.replace('logic [8:0] v;','logic [10:0] v;').replace('commit=v[8]','commit=v[10]').replace('v[7:0],valid','v[9:0],valid')
d=d.replace('wire [31:0] y;',"""wire [31:0] raw_y;
 logic signed [31:0] factor[0:6];
 logic signed [63:0] scaled;
 logic [31:0] pass;
 logic [31:0] y;
 logic signed [63:0] part1,part;
 wire signed [63:0] raw_part;
 integer fi;""").replace(' wire signed [63:0] part;','').replace("32'sd0,y,part);","""32'sd0,raw_y,raw_part);
 // Scale the SiLU x up result while it is written back, preserving both truncations.
 always_ff @(posedge clk)begin
  factor[0]<=c;
  for(fi=1;fi<7;fi=fi+1)factor[fi]<=factor[fi-1];
  scaled<=$signed(raw_y)*factor[6];pass<=raw_y;
  y<=op==12?scaled[47:16]:pass;
  part1<=raw_part;part<=part1;
 end""")
d=d.replace('ATT=10,RESTART=11','ATT=10,RESTART=11,TAIL=12').replace('if(commit && outidx==len-1\'b1)state<=ENDOP;',"""if(commit && outidx==len-1'b1)state<=got==limit?ENDOP:TAIL;""").replace('    ENDOP:begin','    TAIL:if(got==limit)state<=ENDOP;\n    ENDOP:begin')
d=d.replace('state==MAT || state==LOAD','state==MAT || state==LOAD || state==TAIL').replace('state!=MAT && state!=LOAD','state!=MAT && state!=LOAD && state!=TAIL')
put('fastdec.sv',d)

