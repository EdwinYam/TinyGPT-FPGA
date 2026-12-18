from pathlib import Path
def get(p):return Path(p).read_text()
def put(p,s):Path(p).write_text(s)
put('awq.qpf',get('full.qpf').replace('full','awq'))
put('awq.qsf',get('full.qsf').replace('vec0.sv','avec.sv').replace('decoder24.sv','adec.sv').replace('mac128.sv','amac.sv'))
put('avec.sv',get('vec0.sv').replace('12: begin','13: begin n<=h;t<=65536;end\n   12: begin').replace('2,12:y','2,12,13:y'))
m=get('mac128.sv').replace('input wire [1023:0] x','input wire signed [31:0] scale,input wire [1023:0] x').replace('logic signed [31:0] acc;',"""
 logic signed [55:0] acc;
 logic signed [31:0] sc[0:7];
 logic signed [51:0] prod,prod2;
 logic pv,pe,pv2,pe2;
 integer k;
 always_ff @(posedge clk) begin
  sc[0]<=scale;
  for(k=1;k<8;k=k+1)sc[k]<=sc[k-1];
  prod<=tree[6][0]*sc[7];prod2<=prod;
  pv<=!rst&&v[7];pe<=e[7];pv2<=!rst&&pv;pe2<=pe;
 end""")
put('amac.sv',m.replace('done<=v[7]&&e[7]','done<=pv2&&pe2').replace('if(v[7])','if(pv2)').replace('if(e[7]) begin result<=acc+tree[6][0]','if(pe2) begin result<=(acc+prod2)>>>8').replace('acc<=acc+tree[6][0]','acc<=acc+prod2'))
ops=get('prog24.hex').splitlines()
def scale(a,b,p,n=896):return f'0D{a:04X}0000{b:04X}{p:06X}{n:04X}'
ops[49:56]=[scale(7808,896,1792),ops[5],ops[6],scale(7808,896,2688),scale(8704,8704,3584,4864),scale(896,896,0),scale(896,896,896)]
ops[30:32]=ops[5:7]
for j in range(14):ops[10+j]=scale(3712+64*(j//7),5120+j*64,896+j*64,64)
ops[40]='1000000000000000C00000E0'
pos=51200
maps=[]
for l in range(24):
 maps.append(f'{pos:012X}')
 delta=0
 for i in (9,26,32,33,37):
  s=ops[i]
  ops[i]=s[:14]+f'{delta:06X}'+s[20:]
  delta+=int(s[2:6],16)*int(s[20:],16)//8*17
 pos+=delta
put('amap.hex','\n'.join(maps)+'\n')
put('aprog.hex','\n'.join(ops)+'\n')
print(pos,(pos+151936*7//8*17)*32)
d=get('decoder24.sv').replace('prog24','aprog').replace('map24','amap').replace('51323441','51325751').replace('c<=rpage','c<=gemv?256:rpage').replace('op==9','op==13').replace('pc==10 || op==12','pc==10 || (op==13 && (pc<10 || pc>23))')
d=d.replace("27'h0800000+base","(pc==0?27'h0800000:27'h0780000)+base").replace("25'h780000+","25'h0+").replace('fire,eor,vec,act','fire,eor,vec,scale,act').replace('logic fire,eor;',"""
 logic fire,eor;
 logic [4:0] beat;
 logic [255:0] scales;
 logic [31:0] scale;
 logic [24:0] headptr;""").replace('grp<=0;end','grp<=0;beat<=0;end').replace('if(!got[0]) lo<=data;',"""
     beat<=beat==16?0:beat+1'b1;
     if(beat==0) scales<=data;
     else if(beat[0]) lo<=data;""").replace('vec<={data,lo};','vec<={data,lo};scale<=scales[31:0];scales<=scales>>32;')
import re
d=re.sub(r'else if\(op==18\)base<=.*','else if(op==18)base<=headptr;',d)
d=re.sub(r'param0\+\(src==38.*','param0+map[23:0];',d)
d=re.sub(r'if\(gemv\)limit<=.*',"""if(gemv)begin
      case(pc)
       9:limit<=1904;
       26:limit<=13328;
       46:limit<=chunk==37?5712:60928;
       default:limit<=72352;
      endcase
     end""",d)
d=d.replace('layer<=0;chunk<=0;',f"layer<=0;chunk<=0;headptr<={pos};").replace("chunk<=chunk+1'b1;pc<=45;","chunk<=chunk+1'b1;pc<=46;headptr<=headptr+60928;").replace("else pc<=pc+1'b1;","""else case(pc)
      4:pc<=54;54:pc<=5;6:pc<=9;
      29:pc<=52;52:pc<=30;32:pc<=49;51:pc<=33;
      34:pc<=53;53:pc<=35;42:pc<=55;55:pc<=43;44:pc<=46;
      default:pc<=pc+1'b1;
     endcase""")
put('adec.sv',d)

