using System;
using System.IO;
using System.Linq;
using System.Text.Json;
public class Float0 {
 static BinaryReader file;
 static JsonElement tensors;
 static long off;
 static int[] hw;
 static int pos;
 static double[] Read(string key,int row=0,int count=0){
  var t=tensors.GetProperty(key);
  var d=t.GetProperty("data_offsets");
  long start=d[0].GetInt64();
  if(count==0)count=(int)(d[1].GetInt64()-start)/2;
  file.BaseStream.Position=off+start+row*count*2L;
  byte[] bytes=file.ReadBytes(count*2);
  double[] z=new double[count];
  for(int i=0;i<count;i++)z[i]=BitConverter.Int32BitsToSingle(BitConverter.ToUInt16(bytes,i*2)<<16);
  return z;
 }
 static double[] Layer(string name)=>Read("model.layers.0."+name);
 static double[] Norm(double[] x,string key){
  var y=Layer(key+"_layernorm.weight");
  double d=Math.Sqrt(x.Average(v=>v*v)+1e-6);
  for(int i=0;i<896;i++)y[i]*=x[i]/d;
  return y;
 }
 static double[] Gemv(double[] x,string key,bool bias=false){
  string name=key+"_proj.";
  double[] weights=Layer(name+"weight");
  double[] y=bias?Layer(name+"bias"):new double[weights.Length/x.Length];
  for(int i=0;i<y.Length;i++){
   double total=0;
   for(int j=0;j<x.Length;j++)total+=weights[i*x.Length+j]*x[j];
   y[i]+=total;
  }
  return y;
 }
 static double[] Rope(double[] x){
  var y=new double[x.Length];
  for(int i=0;i<x.Length;i++){
   double angle=pos*Math.Pow(1e6,-(i%32)/32.0);
   y[i]=Math.Cos(angle)*x[i]+(i%64<32?-1:1)*Math.Sin(angle)*x[i^32];
  }
  return y;
 }
 static void Check(string name,double[] y,int addr){
  double xx=0,yy=0,xy=0,err=0,mx=0;
  for(int i=0;i<y.Length;i++){
   double a=hw[addr+i]/65536.0,b=y[i];
   xx+=a*a;yy+=b*b;xy+=a*b;err+=(a-b)*(a-b);mx=Math.Max(mx,Math.Abs(a-b));
  }
  Console.WriteLine($"{pos},{name},{xy/Math.Sqrt(xx*yy):F8},{Math.Sqrt(err/y.Length):F8},{mx:F8}");
 }
 public static void Run(string dir,string prefix){
  Directory.SetCurrentDirectory(dir);
  file=new BinaryReader(File.OpenRead("../qwen_fpga/model.safetensors"));
  off=file.ReadInt64()+8;tensors=JsonDocument.Parse(file.ReadBytes((int)off-8)).RootElement;
  double[] pastK=null,pastV=null;
  Console.WriteLine("pos,stage,cosine,rmse,max_abs");
  for(pos=0;pos<2;pos++){
   hw=new int[20224];Buffer.BlockCopy(File.ReadAllBytes(prefix+pos+".bin"),0,hw,0,20224*4);
   var x=Read("model.embed_tokens.weight",pos==0?9707:1879,896);
   Check("embedding",x,0);
   var n=Norm(x,"input");Check("norm",n,896);
   var q=Gemv(n,"self_attn.q",true);Check("Q",q,2688);
   var k=Gemv(n,"self_attn.k",true);Check("K",k,3584);
   var v=Gemv(n,"self_attn.v",true);Check("V",v,3712);
   q=Rope(q);k=Rope(k);Check("Qrot",q,3840);Check("Krot",k,4736);
   var att=new double[896];
   for(int h=0;h<14;h++){
    int g=h/7*64;double prev=0,cur=0;
    for(int i=0;i<64;i++){
     if(pos==1)prev+=q[h*64+i]*pastK[g+i]/8;
     cur+=q[h*64+i]*k[g+i]/8;
    }
    double alpha=pos==0?1:1/(1+Math.Exp(prev-cur));
    for(int i=0;i<64;i++)att[h*64+i]=pos==0?v[g+i]:alpha*v[g+i]+(1-alpha)*pastV[g+i];
   }
   pastK=k;pastV=v;Check("attention",att,5120);
   var residual=Gemv(att,"self_attn.o");
   for(int i=0;i<896;i++)residual[i]+=x[i];
   Check("residual",residual,6912);
   n=Norm(residual,"post_attention");
   var gate=Gemv(n,"mlp.gate");var up=Gemv(n,"mlp.up");
   for(int i=0;i<4864;i++)gate[i]=gate[i]*up[i]/(1+Math.Exp(-gate[i]));
   Check("swiglu",gate,8704);
   var y=Gemv(gate,"mlp.down");
   for(int i=0;i<896;i++)y[i]+=residual[i];
   Check("output",y,19328);
  }
  file.Close();
 }
}
