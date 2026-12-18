using System;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Collections.Generic;
using System.Text.Json;
using System.Threading.Tasks;
using System.Runtime.CompilerServices;
using V=System.Numerics.Vector<float>;
public partial class Sweep{
 public static int[] test={9707,785,13048,3838,12522,40,4340,9064,4498,1986,32,1249,6713,10234,5050,5501,15191,1654,3872,641,15216,5404,2132,2610};
 static int[] cal={2082,1925,2121,2679,3036,11526,2461,23085,10494,6865,3862,1359,7771,7985,35127,40451,7812,4418,10253,8078,4021,9885,10061,47866,15364,4792,27989,3966,2124,1519,7941,6025};
 static BinaryReader f;
 static long off;
 static JsonElement ts;
 static string mode;
 static string pre;
 static int layer;
 static Dictionary<string,float[][]> acts=new Dictionary<string,float[][]>();
 static Dictionary<string,float[]> scales=new Dictionary<string,float[]>();
 static ParallelOptions po=new ParallelOptions{MaxDegreeOfParallelism=5};
 static float[] Read(string k,int start=0,int length=0){
  var e=ts.GetProperty(k).GetProperty("data_offsets");
  long p=e[0].GetInt64();
  if(length==0)length=(int)(e[1].GetInt64()-p)/2;
  f.BaseStream.Position=off+p+start*2L;
  byte[] bytes=f.ReadBytes(length*2);
  var a=new float[length];
  for(int i=0;i<length;i++)a[i]=BitConverter.Int32BitsToSingle(BitConverter.ToUInt16(bytes,i*2)<<16);
  return a;
 }
 [MethodImpl(MethodImplOptions.AggressiveInlining)]
 static float Dot(float[] a,int start,float[] b,int n){
  V s=V.Zero;
  for(int j=0;j<n;j+=V.Count)s+=new V(a,start+j)*new V(b,j);
  return Vector.Sum(s);
 }
 static float[][] Norm(float[][] x,string key){
  var g=Read(key);
  return x.Select(r=>{var a=new float[896];float d=1/MathF.Sqrt(Dot(r,0,r,896)/896+1e-6f);
  for(int j=0;j<896;j++)a[j]=r[j]*d*g[j];return a;}).ToArray();
 }
 static void RoundW(float[] w,int start,int n,int group,int lim){
  for(int t=start;t<start+n;t+=group){
   V mx=V.Zero;for(int j=t;j<t+group;j+=V.Count)mx=Vector.Max(mx,Vector.Abs(new V(w,j)));
   float peak=0;for(int j=0;j<V.Count;j++)peak=Math.Max(peak,mx[j]);
   if(peak==0)continue;
   float s=peak/lim;
   V vs=new V(s);
   for(int j=t;j<t+group;j+=V.Count)(Vector.Round(new V(w,j)/vs)*vs).CopyTo(w,j);
  }
 }
 static float[][] Input(float[][] x,float[] s){
  return x.Select(r=>{float[] a=new float[r.Length];for(int j=0;j<a.Length;j++)a[j]=r[j]/s[j];
   RoundW(a,0,a.Length,a.Length,127);return a;}).ToArray();
 }
 static float[] Search(string key,string k,int n,int m,int group,int bits){
  var x=acts[key];var avg=new float[m];
  foreach(var r in x)for(int j=0;j<m;j++)avg[j]+=Math.Abs(r[j])/x.Length;
  int count=Math.Min(64,n);
  var w=new float[count*m];
  for(int i=0;i<count;i++)Read(k,i*(n/count)*m,m).CopyTo(w,i*m);
  var refout=new float[count*x.Length];
  for(int i=0;i<count;i++)for(int t=0;t<x.Length;t++)refout[i*x.Length+t]=Dot(w,i*m,x[t],m);
  float[] best=null;double min=double.MaxValue;
  foreach(float alpha in new float[]{0,.15f,.3f,.45f,.6f,.75f,.9f}){
   float[] s=avg.Select(v=>MathF.Pow(Math.Max(1e-6f,v),alpha)).ToArray();
   float mid=MathF.Sqrt(s.Max()*s.Min());for(int j=0;j<m;j++)s[j]=Math.Clamp(s[j]/mid,.0625f,16f);
   var q=Input(x,s);float[] tmp=new float[m];double loss=0;
   for(int i=0;i<count;i++){
    for(int j=0;j<m;j++)tmp[j]=w[i*m+j]*s[j];
    RoundW(tmp,0,m,group,bits);
    for(int t=0;t<x.Length;t++){
     double delta=Dot(tmp,0,q[t],m)-refout[i*x.Length+t];loss+=delta*delta;
    }
   }
   if(loss<min){min=loss;best=s;}
  }
  return best;
 }
 static float[][] P(float[][] x,string type,int n){
  bool head=type=="head";string key=head?"model.embed_tokens":pre+type+"_proj";
  int m=x[0].Length;
  bool att=type.StartsWith("self_attn");
  bool mixed=mode.Contains("mix");
  bool awq=mode.Contains("awq");
  int bits=mixed&&att?127:7;
  int group=mode.Contains("g128")?128:m;
  var y=x.Select(_=>new float[n]).ToArray();
  float[] bias=type=="self_attn.v"?Read(key+".bias"):new float[n];
  float[] s=null;
  if(mode=="bf")acts[key]=x.Take(cal.Length).ToArray();
  else {
   s=awq?Search(key,key+".weight",n,m,group,bits):Enumerable.Repeat(1f,m).ToArray();
   scales[key]=s;
   x=Input(x,s);
  }
  for(int st=0;st<n;st+=8192){
   int rows=Math.Min(8192,n-st);
   var w=Read(key+".weight",st*m,rows*m);
   Parallel.For(0,rows,po,i=>{
    int a=i*m;
    if(s!=null){
     if(awq)for(int j=0;j<m;j++)w[a+j]*=s[j];
     RoundW(w,a,m,group,bits);
    }
    for(int t=0;t<x.Length;t++)y[t][st+i]=bias[st+i]+Dot(w,a,x[t],m);
   });
  }
  return y;
 }
 static float[][] RunOne(int[] ids){
  var x=ids.Select(id=>Read("model.embed_tokens.weight",id*896,896)).ToArray();
  for(layer=0;layer<24;layer++){
   pre="model.layers."+layer+".";
   var n=Norm(x,pre+"input_layernorm.weight");
   var v=P(n,"self_attn.v",128);
   var a=v.Select(r=>Enumerable.Range(0,896).Select(i=>r[i/448*64+i%64]).ToArray()).ToArray();
   var o=P(a,"self_attn.o",896);
   for(int t=0;t<x.Length;t++)for(int j=0;j<896;j++)x[t][j]+=o[t][j];
   n=Norm(x,pre+"post_attention_layernorm.weight");
   var g=P(n,"mlp.gate",4864);var u=P(n,"mlp.up",4864);
   for(int t=0;t<x.Length;t++)for(int j=0;j<4864;j++)g[t][j]*=u[t][j]/(1+MathF.Exp(-g[t][j]));
   var d=P(g,"mlp.down",896);
   for(int t=0;t<x.Length;t++)for(int j=0;j<896;j++)x[t][j]+=d[t][j];
  }
  return P(Norm(x,"model.norm.weight"),"head",151936);
 }
 static void Score(float[][] a,float[][] b){
  int top=0,five=0;double cos=0,kl=0;
  using var log=new StreamWriter(mode+".csv");
  log.WriteLine("id,bf16,pred,rank,cosine,kl");
  for(int t=0;t<test.Length;t++){
   var x=a[t];var y=b[t];
   double xx=0,yy=0,xy=0,sx=0,sy=0,k=0;
   int i=Array.IndexOf(x,x.Max()),j=Array.IndexOf(y,y.Max());
   int rank=1+y.Count(v=>v>y[i]);
   if(i==j)top++;if(rank<=5)five++;
   for(int r=0;r<x.Length;r++){
    double p=Math.Exp(x[r]-x[i]);sx+=p;sy+=Math.Exp(y[r]-y[j]);k+=p*(x[r]-x[i]-y[r]+y[j]);xx+=x[r]*x[r];yy+=y[r]*y[r];xy+=x[r]*y[r];
   }
   double c=xy/Math.Sqrt(xx*yy),d=k/sx+Math.Log(sy/sx);cos+=c;kl+=d;
   log.WriteLine($"{test[t]},{i},{j},{rank},{c:F6},{d:F6}");
  }
  File.AppendAllText("summary.csv",$"{mode},{top},{five},{cos/test.Length:F6},{kl/test.Length:F6}\n");
 }
 public static void Run(string root){
  Directory.SetCurrentDirectory(root);
  f=new BinaryReader(File.OpenRead("../qwen_fpga/model.safetensors"));off=f.ReadInt64()+8;ts=JsonDocument.Parse(f.ReadBytes((int)off-8)).RootElement;
  File.WriteAllText("summary.csv","method,top1_count,top5_count,mean_cos,mean_KL\n");
  mode="bf";var a=RunOne(cal.Concat(test).ToArray()).Skip(cal.Length).ToArray();
  using(var file=new BinaryWriter(File.Create("bf.logits"))) foreach(var row in a)foreach(float z in row)file.Write(z);
  foreach(string name in new[]{"row","g128","awq_g128","mix","mix_g128","mix_awq_g128"}){
   mode=name;Score(a,RunOne(test));
   if(mode.Contains("awq"))using(var sf=new BinaryWriter(File.Create(mode+".scales")))foreach(var item in scales){sf.Write(item.Key);sf.Write(item.Value.Length);foreach(var v in item.Value)sf.Write(v);}
  }
  f.Close();
 }
}
