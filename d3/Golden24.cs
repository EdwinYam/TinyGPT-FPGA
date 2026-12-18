using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Text.Json;
public class Golden24 {
 static byte[] packed;
 static Dictionary<string,string[]> layout;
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
 static void Quant(int[] x){
  int peak=x.Max(a=>Math.Abs(a));
  long gain=(127L<<32)/Math.Max(peak,1);step=((long)peak<<8)/127;
  if(gain>int.MaxValue||step>int.MaxValue)throw new Exception("scale overflow");
  weights=x.Select(a=>checked((int)((a*gain+2147483648L)>>32))).ToArray();
 }
 static int[] Mat(string key,bool bias=false){
  var t=layout[key+".weight"];int offset=int.Parse(t[1]),rows=int.Parse(t[2]),scale=247123712+int.Parse(t[4]);
  int[] y=bias?Load(key+".bias"):new int[rows];
  if(weights.Length!=int.Parse(t[3]))throw new Exception("shape");
  for(int r=0;r<rows;r++){
   int dot=0;
   for(int i=0;i<weights.Length;i+=2){
    int v=packed[offset++];dot+=(((v&15)^8)-8)*weights[i]+(((v>>4)^8)-8)*weights[i+1];
   }
   long sc=(long)Math.Round(BitConverter.ToSingle(packed,scale+r*4)*16777216.0);
   int pre=checked((int)(dot*sc>>8));
   y[r]=checked(y[r]+(int)((pre*step)>>24));
  }
  return y;
 }
 static uint Hash(int[] data){
  uint v=0;
  foreach(int y in data)v=((v<<1)|(v>>31))^(uint)y;
  return v;
 }
 static void Test(int id){
  var x=Load("model.embed_tokens.weight",id,896);
  using var log=new StreamWriter("gold24_"+id+".txt");
  for(int l=0;l<24;l++){
   prefix="model.layers."+l+".";
   Quant(Norm(x,prefix+"input_layernorm.weight"));
   var v=Mat(prefix+"self_attn.v_proj",true);
   var att=new int[896];
   for(int h=0;h<14;h++)Array.Copy(v,(h/7)*64,att,h*64,64);
   Quant(att);var o=Mat(prefix+"self_attn.o_proj");
   for(int i=0;i<896;i++)x[i]=checked(x[i]+o[i]);
   Quant(Norm(x,prefix+"post_attention_layernorm.weight"));
   var g=Mat(prefix+"mlp.gate_proj");var u=Mat(prefix+"mlp.up_proj");
   for(int i=0;i<4864;i++){
    long si=sig[Math.Clamp(2048+(g[i]>>9),0,4095)];
    g[i]=checked((int)((((long)g[i]*si>>16)*u[i])>>16));
   }
   Quant(g);var d=Mat(prefix+"mlp.down_proj");
   for(int i=0;i<896;i++)x[i]=checked(x[i]+d[i]);
   log.WriteLine(Hash(x).ToString("X8"));
  }
  var norm=Norm(x,"model.norm.weight");Quant(norm);
  using(var w=new BinaryWriter(File.Create("final24_"+id+".bin"))){
   foreach(int a in x)w.Write(a);foreach(int a in norm)w.Write(a);foreach(int a in weights)w.Write(a);
  }
  var scores=Mat("model.embed_tokens");int max=scores.Max(),token=Array.IndexOf(scores,max);
  log.WriteLine($"{token} {max} {Hash(scores):X8}");
  Console.WriteLine($"{id} => {token} {max} {Hash(scores):X8}");
 }
 public static void Run(string root,int[] ids){
  Directory.SetCurrentDirectory(root);
  src=new BinaryReader(File.OpenRead("../qwen_fpga/model.safetensors"));
  start=src.ReadInt64()+8;tensors=JsonDocument.Parse(src.ReadBytes((int)start-8)).RootElement;
  packed=File.ReadAllBytes("../qwen_fpga/qwen.bin");
  layout=File.ReadAllLines("../qwen_fpga/layout.txt").Select(l=>l.Split(' ')).ToDictionary(t=>t[0]);
  sig=File.ReadAllLines("sigmoid.hex").Select(l=>Convert.ToInt32(l,16)).ToArray();
  foreach(var id in ids)Test(id);
  src.Close();
 }
}
