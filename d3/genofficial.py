from pathlib import Path
def src(k):return Path(k).read_text()
def put(k,s):Path(k).write_text(s)
put('off16.qpf',src('awq.qpf').replace('awq','off16'))
put('off16.qsf',src('awq.qsf').replace('amac.sv','omac.sv').replace('avec.sv','ovec.sv').replace('adec.sv','odec.sv'))
m=src('amac.sv').replace('INT4 x INT8','asymmetric W4 x INT16').replace('[1023:0]','[2047:0]').replace('[11:0]','[20:0]').replace('[19:0]','[27:0]').replace('[55:0]','[63:0]').replace('[51:0]','[59:0]').replace('sc[0]<=scale;',"""sc[0]<={5'b0,scale[26:0]};""").replace('>>>8','>>>16')
m=m.replace('always_ff @(posedge clk) mul[i]<=$signed(w[4*i+:4])*$signed(x[8*i+:8]);',"""wire signed [4:0] centered=w[4*i+:4]-scale[31:27];
  always_ff @(posedge clk) mul[i]<=centered*$signed(x[16*i+:16]);""")
put('omac.sv',m)
v=src('avec.sv').replace('2147483648','2097152').replace('addq>>>32','addq>>>22').replace('545460846592','136365211648').replace('den<=peak==0?1:peak;','den<=peak<64?64:peak;')
put('ovec.sv',v)
d=src('adec.sv').replace('51325751','514F3136').replace('aprog.hex','oprog.hex').replace('[1015:0]','[2031:0]').replace('[1023:0]','[2047:0]').replace('y[7:0],packx','y[15:0],packx').replace('packx[1015:8]','packx[2031:16]').replace('4:pc<=54;54:pc<=5;6:pc<=9;', '6:pc<=9;').replace('29:pc<=52;52:pc<=30;32:pc<=49;51:pc<=33;', '').replace('34:pc<=53;53:pc<=35;42:pc<=55;55:pc<=43;44:pc<=46;','44:pc<=46;').replace('op==13','op==9').replace(' || (op==9 && (pc<10 || pc>23))','')
put('odec.sv',d.replace('if(op==2 || pc==10)peak','if(op==2 || pc==10 || op==12)peak'))
ops=src('aprog.hex').splitlines()
old=src('prog24.hex').splitlines()
ops[10:24]=old[10:24]
ops[30:32]=old[30:32]
ops[40]='1000000000000000C0000070'
ops[49:]=old[49:]
put('oprog.hex','\n'.join(ops)+'\n')

