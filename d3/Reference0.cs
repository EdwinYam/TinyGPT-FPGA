using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Collections.Generic;
public static class Reference0{
 static int[] c,b,s;
 static byte[] packed;
 static int[] x=new int[20480],act;
 static long step;
 static int[] Hex(string file)=>File.ReadAllLines(file).Select(l=>Convert.ToInt32(l,16)).ToArray();
 static int Sig(long q)=>s[(int)Math.Clamp(2048+(q>>9),0,4095)];
 static void Norm(int a,int dst,int g){
  long ss=3848291;for(int i=0;i<896;i++)ss+=(long)x[a+i]*x[a+i];
  long inv=128562368872L/(long)Math.Sqrt(ss);
  for(int i=0;i<896;i++)x[dst+i]=(int)(((x[a+i]*inv>>16)*c[g+i])>>16);
 }
 static void Quant(int a,int n){
  act=new int[n];
  int peak=0;for(int i=0;i<n;i++)peak=Math.Max(peak,Math.Abs(x[a+i]));
  long gain=(127L<<32)/Math.Max(peak,1);step=((long)peak<<8)/127;
  if(gain>int.MaxValue||step>int.MaxValue)throw new Exception("quant scale");
  for(int i=0;i<n;i++)act[i]=(int)((x[a+i]*gain+2147483648L)>>32);
  if(a==896)act.CopyTo(x,1792);
 }
 static void Proj(int start,int dst,int count,int scale){
  for(int r=0;r<count;r++){
   int dot=0;
   for(int i=0;i<act.Length;i+=2){
    int val=packed[start++];
    dot+=(((val&15)^8)-8)*act[i]+(((val>>4)^8)-8)*act[i+1];
   }
   x[dst+r]=(int)((((long)dot*c[scale+r]>>8)*step)>>24)+(scale<1152?b[scale+r]:0);
  }
 }
 static void Rotary(int a,int d,int n,int pos){
  for(int i=0;i<n;i++)x[d+i]=pos==0?x[a+i]:(int)(((long)x[a+i]*c[16448+(i%64)]+(long)x[a+(i^32)]*b[1152+(i%64)])>>16);
 }
 static void Fixed(int pos){
  Array.Copy(c,14600+pos*896,x,0,896);
  Norm(0,896,12800);Quant(896,896);
  Proj(72884224,2688,896,0);Proj(72425472,3584,128,896);Proj(73285632,3712,128,1024);
  Rotary(2688,3840,896,pos);Rotary(3584,4736,128,pos);
  for(int i=0;i<128;i++)x[20000+i]=pos==0?0:x[4736+i]-x[4864+i];
  for(int h=0;h<14;h++){
   int g=h/7*64;
   long score=0;
   for(int i=0;i<64;i++)score+=(long)x[3840+64*h+i]*x[20000+g+i];
   long alpha=Sig(score>>19);
   for(int i=0;i<64;i++){
    int old=x[4992+g+i],v=x[3712+g+i];
    x[5120+64*h+i]=pos==0?v:old+(int)(((v-old)*alpha)>>16);
   }
  }
  Array.Copy(x,4736,x,4864,128);Array.Copy(x,3712,x,4992,128);
  Quant(5120,896);Proj(72482816,6016,896,1152);
  for(int i=0;i<896;i++)x[6912+i]=x[i]+x[6016+i];
  Norm(6912,7808,13696);Quant(7808,896);
  Proj(68067328,8704,4864,2048);Proj(70246400,13568,4864,6912);
  for(int i=8704;i<13568;i++)x[i]=(int)((((long)x[i]*Sig(x[i])>>16)*x[i+4864])>>16);
  Quant(8704,4864);Proj(194682880,18432,896,11776);
  for(int i=0;i<896;i++)x[19328+i]=x[6912+i]+x[18432+i];
  using(var file=new BinaryWriter(File.Create("expected"+pos+".bin")))for(int i=0;i<20224;i++)file.Write(x[i]);
 }
 public static void Run(string root){
  Directory.SetCurrentDirectory(root);
  c=Hex("coef.hex");b=Hex("bias.hex");s=Hex("sigmoid.hex");packed=File.ReadAllBytes("../qwen_fpga/qwen.bin");
  for(int pos=0;pos<2;pos++){
   Fixed(pos);
   if(File.Exists("sim"+pos+".hex")){
    var actual=File.ReadAllLines("sim"+pos+".hex");
    int errors=0;
    foreach(var j in new int[]{0,896,1792,2688,3584,3712,3840,4736,4864,4992,5120,6016,6912,7808,8704,13568,18432,19328})
      Console.WriteLine(pos+" @"+j+" want "+x[j].ToString("X8")+" got "+actual[j]);
    for(int i=0;i<20224;i++)if(!actual[i].Equals(x[i].ToString("X8"),StringComparison.OrdinalIgnoreCase))errors++;
    Console.WriteLine("sim mismatches "+errors);
   }
  }
 }
}
