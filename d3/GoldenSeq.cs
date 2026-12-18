using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Text.Json;
public class GoldenSeq {
 static byte[] packed;
 static int offset,page;
 static BinaryReader src;
 static JsonElement tensors;
 static long start;
 static int[] sig;
 static string prefix;
 static int[] weights;
 static long step;
 static int[] Load(string key,int row=0,int length=0){
  var e=tensors.GetProperty(key).GetProperty("data_offsets");
  long a=e[0].GetInt64();
  if(length==0)length=(int)(e[1].GetInt64()-a)/2;
  src.BaseStream.Position=start+a+row*length*2L;
  int[] data=new int[length];
  for(int i=0;i<length;i++) data[i]=(int)Math.Round(BitConverter.Int32BitsToSingle(src.ReadUInt16()<<16)*65536.0);
  return data;
 }
 static int[] Norm(int[] x,string key){
  var gamma=Load(key);long s=3848291;
  foreach(int a in x)s=checked(s+(long)a*a);
  long inv=128562368872L/(long)Math.Sqrt(s);
  for(int i=0;i<896;i++)gamma[i]=checked((int)(((x[i]*inv>>16)*gamma[i])>>16));
  return gamma;
 }
 static void Quant(int[] x,int p=0){
  for(int j=0;j<x.Length;j++){
   long factor=BitConverter.ToInt32(packed,page+4*(p+j));
   x[j]=checked((int)(x[j]*factor>>16));
  }
  int peak=x.Max(a=>Math.Abs(a));
  long gain=(32512L<<22)/Math.Max(peak,64);step=((long)peak<<8)/127;
  if(gain>int.MaxValue||step>int.MaxValue)throw new Exception("scale overflow");
  weights=x.Select(a=>checked((int)((a*gain+2097152L)>>22))).ToArray();
 }
 static int[] Mat(string key,bool bias=false){
  bool wide=key.EndsWith("v_proj")||key.EndsWith("o_proj");
  int rows=bias?(key.EndsWith("q_proj")?896:128):key=="model.embed_tokens"?151936:key.Contains("gate_proj")||key.Contains("up_proj")?4864:896;
  int[] y=bias?Load(key+".bias"):new int[rows];
  int group=0;
  for(int r=0;r<rows;r++){
   long acc=0;
   for(int k=0;k<weights.Length;k+=128){
    for(int half=0;half<(wide?2:1);half++){
    int sc=BitConverter.ToInt32(packed,offset+group*4);
    int z=(int)((uint)sc>>27);sc&=0x7ffffff;
    int ptr=offset+32+group*64;
    int dot=0;
    for(int i=k;i<k+128;i+=2){
     int v=packed[ptr++];dot+=((v&15)-z)*weights[i]+((v>>4)-z)*weights[i+1];
    }
    acc+=(long)dot*sc;
    if(++group==8){offset+=544;group=0;}}
   }
   int pre=checked((int)(acc>>16));
   y[r]=checked(y[r]+(int)((pre*step)>>24));
  }
  return y;
 }
 static uint Hash(int[] data){
  uint v=0;
  foreach(int y in data)v=((v<<1)|(v>>31))^(uint)y;
  return v;
 }
 static int[,,] kc=new int[24,8,128],vc=new int[24,8,128];
 static int Sat(long x)=>(int)Math.Clamp(x,-131072,131071);
 static int[] Rope(int[] x,int pos){
  int[] y=new int[x.Length];
  for(int i=0;i<x.Length;i++){
   double a=pos*Math.Pow(1e6,-(i%32)/32.0);
   long c=(long)Math.Round(Math.Cos(a)*32768),s=(long)Math.Round(Math.Sin(a)*32768)*(i%64<32?-1:1);
   y[i]=Sat((Sat(x[i]>>6)*c+Sat(x[i^32]>>6)*s)>>15);
  }
  return y;
 }
 static int[] Att(int l,int pos,int[] q,int[] k,int[] v){
  q=Rope(q,pos);k=Rope(k,pos);
  for(int j=0;j<128;j++){kc[l,pos,j]=k[j];vc[l,pos,j]=Sat(v[j]>>4);}
  int[] a=new int[896];
  for(int h=0;h<14;h++){
   int b=h/7*64;int[] sc=new int[pos+1];
   for(int t=0;t<=pos;t++){
    long dot=0;for(int i=0;i<64;i++)dot+=(long)q[h*64+i]*kc[l,t,b+i];
    sc[t]=(int)(dot>>17);
   }
   int mx=sc.Max();var ex=sc.Select(z=>(int)Math.Round(Math.Exp(-Math.Min(mx-z,1023)/64.0)*65536)).ToArray();
   long inv=(long)Math.Round(16777216.0/Math.Clamp(ex.Sum()>>8,256,2047));
   for(int i=0;i<64;i++){
    long y=0;for(int t=0;t<=pos;t++)y+=vc[l,t,b+i]*((ex[t]*inv+32768)>>16);
    a[h*64+i]=pos==0?v[b+i]:(int)(y>>12);
   }
  }
  return a;
 }
 static int Test(int id,int pos,string tag,int target=-1){
  var x=Load("model.embed_tokens.weight",id,896);
  using var log=new StreamWriter("self16/g_"+tag+".txt");
  offset=25*65536;
  for(int l=0;l<24;l++){
   page=l*65536;
   prefix="model.layers."+l+".";
   Quant(Norm(x,prefix+"input_layernorm.weight"));
   var q=Mat(prefix+"self_attn.q_proj",true);var k=Mat(prefix+"self_attn.k_proj",true);
   var v=Mat(prefix+"self_attn.v_proj",true);
   var att=Att(l,pos,q,k,v);
   Quant(att,896);var o=Mat(prefix+"self_attn.o_proj");
   for(int i=0;i<896;i++)x[i]=checked(x[i]+o[i]);
   var post=Norm(x,prefix+"post_attention_layernorm.weight");Quant(post.ToArray(),2688);
   var g=Mat(prefix+"mlp.gate_proj");Quant(post,1792);var u=Mat(prefix+"mlp.up_proj");
   for(int i=0;i<4864;i++){
    long si=sig[Math.Clamp(2048+(g[i]>>9),0,4095)];
    g[i]=checked((int)((((long)g[i]*si>>16)*u[i])>>16));
   }
   Quant(g,3584);var d=Mat(prefix+"mlp.down_proj");
   for(int i=0;i<896;i++)x[i]=checked(x[i]+d[i]);
   log.WriteLine(Hash(x).ToString("X8"));
  }
  var norm=Norm(x,"model.norm.weight");page=24*65536;Quant(norm,896);
  using(var w=new BinaryWriter(File.Create("self16/g_"+tag+".bin"))){
   foreach(int a in x)w.Write(a);foreach(int a in norm)w.Write(a);foreach(int a in weights)w.Write(a);
  }
  var scores=Mat("model.embed_tokens");int max=scores.Max(),token=Array.IndexOf(scores,max);
  if(offset!=packed.Length)throw new Exception();
  double loss=target<0?0:Math.Log(scores.Sum(a=>Math.Exp((a-max)/65536.0)))+(max-scores[target])/65536.0;
  File.AppendAllText("self16/ref.csv",$"{tag},{id},{pos},{token},{target},{loss}\n");
  log.WriteLine($"{token} {max} {Hash(scores):X8}");
  return token;
 }
 public static void Run(string root,int[] ids){
  Directory.SetCurrentDirectory(root);
  src=new BinaryReader(File.OpenRead("../qwen_fpga/model.safetensors"));
  start=src.ReadInt64()+8;tensors=JsonDocument.Parse(src.ReadBytes((int)start-8)).RootElement;
  packed=File.ReadAllBytes("seq8.bin");
  sig=File.ReadAllLines("sigmoid.hex").Select(l=>Convert.ToInt32(l,16)).ToArray();
  File.WriteAllText("self16/ref.csv","tag,id,pos,token,target,nll\n");
  int id=9707;
  for(int i=0;i<8;i++){id=Test(id,i,"auto"+i);if(id>=151643)break;}
  int line=0;
  foreach(string text in File.ReadLines("self16/tokens.txt")){
   var v=text.Split(' ').Select(int.Parse).ToArray();
   for(int i=0;i<v.Length-1;i++)Test(v[i],i,"s"+line+"p"+i,v[i+1]);
   line++;
  }
  foreach(int x in ids)Test(x,0,"id"+x);
  src.Close();
 }
}
