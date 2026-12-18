using System;
using System.IO;
using System.Linq;
using System.Text.Json;
public class FP24{
 static BinaryReader f;
 static JsonElement ts;
 static long off;
 static string prefix;
 static double[] Load(string name,int row=0,int length=0){
  var e=ts.GetProperty(name).GetProperty("data_offsets");
  long start=e[0].GetInt64();
  if(length==0)length=(int)(e[1].GetInt64()-start)/2;
  f.BaseStream.Position=off+start+row*length*2L;
  var b=f.ReadBytes(length*2);
  var y=new double[length];
  for(int i=0;i<length;i++)y[i]=BitConverter.Int32BitsToSingle(BitConverter.ToUInt16(b,i*2)<<16);
  return y;
 }
 static double[][] Norm(double[][] x,string key){
  double[] gamma=Load(key);
  return x.Select(r=>{double d=Math.Sqrt(r.Average(v=>v*v)+1e-6);return r.Select((v,i)=>v*gamma[i]/d).ToArray();}).ToArray();
 }
 static double[][] Proj(double[][] x,string key,int n,bool bias=false){
  double[] b=bias?Load(key+".bias"):new double[n];
  int m=x[0].Length;
  var y=x.Select(_=>new double[n]).ToArray();
  for(int i=0;i<n;i+=128){
   double[] w=Load(key+".weight",i/128,128*m);
   for(int t=0;t<x.Length;t++){
    var r=x[t];
    for(int k=0;k<128;k++){
     double total=b[i+k];
     for(int j=0;j<m;j++)total+=r[j]*w[k*m+j];
     y[t][i+k]=total;
    }
   }
  }
  return y;
 }
 static void Add(double[][] x,double[][] a){
  for(int i=0;i<x.Length;i++)for(int j=0;j<896;j++)x[i][j]+=a[i][j];
 }
 public static void Run(string root,int[] ids){
  Directory.SetCurrentDirectory(root);
  f=new BinaryReader(File.OpenRead("../qwen_fpga/model.safetensors"));off=f.ReadInt64()+8;
  ts=JsonDocument.Parse(f.ReadBytes((int)off-8)).RootElement;
  var x=ids.Select(id=>Load("model.embed_tokens.weight",id,896)).ToArray();
  for(int l=0;l<24;l++){
   prefix="model.layers."+l+".";
   var n=Norm(x,prefix+"input_layernorm.weight");
   var v=Proj(n,prefix+"self_attn.v_proj",128,true);
   var att=v.Select(row=>Enumerable.Range(0,896).Select(i=>row[i/448*64+i%64]).ToArray()).ToArray();
   Add(x,Proj(att,prefix+"self_attn.o_proj",896));
   n=Norm(x,prefix+"post_attention_layernorm.weight");
   var gate=Proj(n,prefix+"mlp.gate_proj",4864);
   var up=Proj(n,prefix+"mlp.up_proj",4864);
   for(int t=0;t<x.Length;t++)for(int i=0;i<4864;i++)gate[t][i]*=up[t][i]/(1+Math.Exp(-gate[t][i]));
   Add(x,Proj(gate,prefix+"mlp.down_proj",896));
  }
  var last=Norm(x,"model.norm.weight");
  var result=Proj(last,"model.embed_tokens",151936);
  for(int t=0;t<ids.Length;t++){
   var scores=result[t];
   int best=Array.IndexOf(scores,scores.Max());
   int quant=int.Parse(File.ReadAllLines("gold24_"+ids[t]+".txt").Last().Split(' ')[0]);
   Console.WriteLine($"{ids[t]} {best} {scores[best]:F6} {quant} {scores[quant]:F6} {1+scores.Count(s=>s>scores[quant])}");
  }
  f.Close();
 }
}
