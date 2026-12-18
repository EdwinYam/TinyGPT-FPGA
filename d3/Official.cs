using System;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Collections.Generic;
using System.Text.Json;
using System.Threading.Tasks;
using System.Runtime.CompilerServices;
using V=System.Numerics.Vector<float>;
public partial class Official{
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
 public static bool aw,gpt;
 static int[] order={0,4,1,5,2,6,3,7};
 static byte[] image=null;
 static int pos;
 static byte[] Bytes(string k,int start=0,int len=0){
  var e=ts.GetProperty(k).GetProperty("data_offsets");long p=e[0].GetInt64();
  f.BaseStream.Position=off+p+start;
  if(len==0)len=(int)(e[1].GetInt64()-p);
  var b=f.ReadBytes(len);if(b.Length!=len)throw new EndOfStreamException();return b;
 }
 static float[] Read(string k,int start=0,int length=0){
  var b=Bytes(k,start*2,length*2);float[] a=new float[b.Length/2];
  bool bf=ts.GetProperty(k).GetProperty("dtype").GetString()=="BF16";
  for(int j=0;j<a.Length;j++)a[j]=bf?BitConverter.Int32BitsToSingle(BitConverter.ToUInt16(b,j*2)<<16):(float)BitConverter.ToHalf(b,j*2);
  return a;
 }
 static void Put(int p,int v)=>BitConverter.TryWriteBytes(image.AsSpan(p),v);
 static int Nib(byte[] a,int i)=>a[i>>1]>>((i&1)*4)&15;
 static void Matrix(string k,int n,int m,int st,float[] w,bool head){
  var sc=head?null:Read(k+".scales");var z=head?null:Bytes(k+".qzeros");var q=head?null:Bytes(k+".qweight");
  if(!head&&gpt){
   var idx=Bytes(k+".g_idx");for(int i=0;i<m;i++)if(BitConverter.ToInt32(idx,i*4)!=i/128)throw new Exception("g_idx");
  }
  Parallel.For(0,n,po,r=>{
   int col=aw?(r&~7)+order[r&7]:r;
   for(int a=0;a<m;a+=128){
    int i=r*m+a,group=i/128,p=pos+group/8*544,h=p+32+group%8*64;
    int zero;float s;
    if(head){
     float lo=0,hi=0;
     for(int j=i;j<i+128;j++){lo=Math.Min(lo,w[j]);hi=Math.Max(hi,w[j]);}
     s=Math.Max((hi-lo)/15,1e-7f);zero=(int)MathF.Round(-lo/s);
    }else{
     s=sc[a/128*n+r];zero=Nib(z,a/128*n+col)+(gpt?1:0);
    }
    if(image!=null){
     int scale=checked((int)Math.Round(s*16777216.0));
     if(scale<0||scale>=1<<27||zero>16)throw new Exception("scale");
     Put(p+group%8*4,scale|(zero<<27));
    }
    for(int j=0;j<128;j++){
     int v=head?Math.Clamp((int)MathF.Round(w[i+j]/s)+zero,0,15):Nib(q,aw?(a+j)*n+col:((a+j)/8*n+r)*8+(j&7));
     w[i+j]=(v-zero)*s;
     if(image!=null)image[h+j/2]|=(byte)(v<<(4*(j&1)));
    }
   }
  });
  pos+=n*m/1024*544;
 }
 static float[][] P(float[][] x,string type,int n){
  bool head=type=="head";string key=head?(aw?"lm_head":"model.embed_tokens"):pre+type+"_proj";
  int m=x[0].Length;
  var y=x.Select(_=>new float[n]).ToArray();
  float[] bias=type=="self_attn.v"?Read(key+".bias"):new float[n];
  bool packed=mode.EndsWith("_H4");
  if(!head||packed)x=x.Select(v=>{
   var a=(float[])v.Clone();
   if(mode.Contains("_A8"))RoundW(a,0,m,m,127);
   else if(mode.Contains("_A16"))for(int i=0;i<m;i++)a[i]=(float)(Half)a[i];
   else if(mode.Contains("_I16"))RoundW(a,0,m,m,32512);
   return a;
  }).ToArray();
  for(int st=0;st<n;st+=8192){
   int rows=Math.Min(8192,n-st);
   var w=head||!(aw||gpt)?Read(key+".weight",st*m,rows*m):new float[rows*m];
   if(head?packed:aw||gpt)Matrix(key,rows,m,st,w,head);
   Parallel.For(0,rows,po,i=>{
    for(int t=0;t<x.Length;t++)y[t][st+i]=bias[st+i]+Dot(w,i*m,x[t],m);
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
  File.AppendAllText(mode.Split('_')[0]+".csv",$"{mode},{top},{five},{cos/test.Length:F6},{kl/test.Length:F6}\n");
 }
 static void Open(string name){
  aw=name=="AWQ";gpt=name=="GPTQ-Int4";
  f=new BinaryReader(File.OpenRead(aw||gpt?"D:/Qwen535/"+name+".safetensors":"../qwen_fpga/model.safetensors"));
  off=f.ReadInt64()+8;ts=JsonDocument.Parse(f.ReadBytes((int)off-8)).RootElement;
 }
 public static void Run(string root,string name){
  Directory.SetCurrentDirectory(root);
  var first=test;var more=File.ReadLines("holdout/awq_g128.csv").Skip(1).Select(l=>int.Parse(l.Split(',')[0])).ToArray();
  var ids=first.Concat(more).ToArray();
  var a=new float[ids.Length][];int t=0;
  foreach(var path in new[]{"bf.logits","holdout/bf.logits"}){
   using var r=new BinaryReader(File.OpenRead(path));
   while(r.BaseStream.Position<r.BaseStream.Length){
    var b=new float[151936];Buffer.BlockCopy(r.ReadBytes(151936*4),0,b,0,151936*4);a[t++]=b;
   }
  }
  if(t!=ids.Length)throw new Exception();
  Open(name);
  File.WriteAllText("official/"+name+".csv","method,top1_count,top5_count,mean_cos,mean_KL\n");
  foreach(string variant in aw||gpt?new[]{"A16","A8","I16_H4","A16_H4","A8_H4","A32"}:new[]{"A16","A8"}){
   mode="official/"+name+"_"+variant;pos=25*65536;
   var y=RunOne(ids);
   mode+="_24";test=first;Score(a,y);
   mode=mode.Replace("_24","_64");test=more;Score(a.Skip(24).ToArray(),y.Skip(24).ToArray());
  }
  f.Close();
 }
}
