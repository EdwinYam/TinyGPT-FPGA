using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Text.Json;
public class GoldenOfficial {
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
 static int[] Meta(string key,int count){
  int start=key=="model.norm.weight"?24*65536:page+(key.EndsWith(".bias")?63488:key.Contains("post_attention")?54784:51200);
  var a=new int[count];Buffer.BlockCopy(packed,start,a,0,count*4);return a;
 }
 static int[] Norm(int[] x,string key){
  var gamma=Meta(key,896);long s=3848291;
  foreach(int a in x)s=checked(s+(long)a*a);
  long inv=128562368872L/(long)Math.Sqrt(s);
  for(int i=0;i<896;i++)gamma[i]=checked((int)(((x[i]*inv>>16)*gamma[i])>>16));
  return gamma;
 }
 static void Quant(int[] x,int p=0){
  int peak=x.Max(a=>Math.Abs(a));
  long gain=(32512L<<22)/Math.Max(peak,64);step=((long)peak<<8)/127;
  if(gain>int.MaxValue||step>int.MaxValue)throw new Exception("scale overflow");
  weights=x.Select(a=>checked((int)((a*gain+2097152L)>>22))).ToArray();
 }
 static int[] Mat(string key,bool bias=false){
  int rows=bias?128:key=="model.embed_tokens"?151936:key.Contains("gate_proj")||key.Contains("up_proj")?4864:896;
  int[] y=bias?Meta(key+".bias",128):new int[rows];
  int group=0;
  for(int r=0;r<rows;r++){
   long acc=0;
   for(int k=0;k<weights.Length;k+=128){
    int sc=BitConverter.ToInt32(packed,offset+group*4);
    int z=(int)((uint)sc>>27);sc&=0x7ffffff;
    int ptr=offset+32+group*64;
    int dot=0;
    for(int i=k;i<k+128;i+=2){
     int v=packed[ptr++];dot+=((v&15)-z)*weights[i]+((v>>4)-z)*weights[i+1];
    }
    acc+=(long)dot*sc;
    if(++group==8){offset+=544;group=0;}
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
 static void Test(int id){
  var x=Load("model.embed_tokens.weight",id,896);
  using var log=new StreamWriter("official/gold_"+id+".txt");
  offset=25*65536;
  for(int l=0;l<24;l++){
   page=l*65536;
   prefix="model.layers."+l+".";
   Quant(Norm(x,prefix+"input_layernorm.weight"));
   var v=Mat(prefix+"self_attn.v_proj",true);
   var att=new int[896];
   for(int h=0;h<14;h++)Array.Copy(v,(h/7)*64,att,h*64,64);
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
  using(var w=new BinaryWriter(File.Create("official/final_"+id+".bin"))){
   foreach(int a in x)w.Write(a);foreach(int a in norm)w.Write(a);foreach(int a in weights)w.Write(a);
  }
  var scores=Mat("model.embed_tokens");int max=scores.Max(),token=Array.IndexOf(scores,max);
  if(offset!=packed.Length)throw new Exception();
  using(var file=new BinaryWriter(File.Create("official/scores_"+id+".bin")))foreach(int v in scores)file.Write(v);
  log.WriteLine($"{token} {max} {Hash(scores):X8}");
  Console.WriteLine($"{id} => {token} {max} {Hash(scores):X8}");
 }
 public static void Run(string root,int[] ids){
  Directory.SetCurrentDirectory(root);
  src=new BinaryReader(File.OpenRead("../qwen_fpga/model.safetensors"));
  start=src.ReadInt64()+8;tensors=JsonDocument.Parse(src.ReadBytes((int)start-8)).RootElement;
  packed=File.ReadAllBytes("off16.bin");
  sig=File.ReadAllLines("sigmoid.hex").Select(l=>Convert.ToInt32(l,16)).ToArray();
  foreach(var id in ids)Test(id);
  src.Close();
 }
}
