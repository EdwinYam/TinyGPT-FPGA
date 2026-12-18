using System;
using System.IO;
using System.Linq;
public static class Build24{
 public static void Run(string path){
 Directory.SetCurrentDirectory(path);
 using var f=new BinaryReader(File.OpenRead("../qwen_fpga/model.safetensors"));
 long off=8+f.ReadInt64();
 f.BaseStream.Position=off;
 using var q=new BinaryReader(File.OpenRead("../qwen_fpga/qwen.bin"));
 using var meta=new BinaryWriter(File.Create("extra.bin"));
 int Bf(ushort v)=>(int)Math.Round(BitConverter.Int32BitsToSingle(v<<16)*65536.0);
 var lines=File.ReadAllLines("../qwen_fpga/layout.txt").Select(x=>x.Split(' ')).ToArray();
 for(int l=0;l<24;l++){
 var page=new int[16384];
 void Put(string key,int p,int n,bool scale){
 var t=lines.Single(a=>a[0]=="model.layers."+l+"."+key);
 q.BaseStream.Position=scale?247123712+long.Parse(t[4]):long.Parse(t[1]);
 for(int j=0;j<n;j++)page[p+j]=scale?(int)Math.Round(q.ReadSingle()*16777216.0):Bf(q.ReadUInt16());
 }
 Put("self_attn.q_proj.weight",0,896,true);
 Put("self_attn.k_proj.weight",896,128,true);
 Put("self_attn.v_proj.weight",1024,128,true);
 Put("self_attn.o_proj.weight",1152,896,true);
 Put("mlp.gate_proj.weight",2048,4864,true);
 Put("mlp.up_proj.weight",6912,4864,true);
 Put("mlp.down_proj.weight",11776,896,true);
 Put("input_layernorm.weight",12800,896,false);
 Put("post_attention_layernorm.weight",13696,896,false);
 Put("self_attn.q_proj.bias",14848,896,false);
 Put("self_attn.k_proj.bias",15744,128,false);
 Put("self_attn.v_proj.bias",15872,128,false);
 foreach(int a in page)meta.Write(a);
 }
 q.BaseStream.Position=247121920;
 for(int j=0;j<896;j++)meta.Write(Bf(q.ReadUInt16()));
 q.BaseStream.Position=247123712;
 for(int j=0;j<151936;j++)meta.Write((int)Math.Round(q.ReadSingle()*16777216.0));
 meta.BaseStream.Position=4194304;
 int peak=0;
 byte[] buf=new byte[1792];int[] emb=new int[896];byte[] row=new byte[3584];
 for(int i=0;i<151936;i++){
 f.BaseStream.ReadExactly(buf);
 for(int j=0;j<896;j++){
 int a=Bf(BitConverter.ToUInt16(buf,2*j));peak=Math.Max(peak,Math.Abs(a));emb[j]=a;
 }
 Buffer.BlockCopy(emb,0,row,0,3584);meta.Write(row);
 }
 Console.WriteLine("Peak embedding Q16: "+peak+" total bytes "+meta.BaseStream.Length);
 meta.Flush();meta.BaseStream.Position=0;
 using var sums=new StreamWriter("extra.sum");
 uint sum=0;
 byte[] chunk=new byte[4194304];
 for(;;){
 int n=meta.BaseStream.ReadAtLeast(chunk,chunk.Length,false);
 if(n==0)break;
 for(int j=0;j<n;j+=4)sum=unchecked(sum+BitConverter.ToUInt32(chunk,j));
 sums.WriteLine(sum.ToString("X8"));
 }
 }
}
