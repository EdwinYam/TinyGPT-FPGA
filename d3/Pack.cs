public partial class Sweep {
 public static void Pack(string root){
  Directory.SetCurrentDirectory(root);
  f=new BinaryReader(File.OpenRead("../qwen_fpga/model.safetensors"));off=f.ReadInt64()+8;ts=JsonDocument.Parse(f.ReadBytes((int)off-8)).RootElement;
  using(var r=new BinaryReader(File.OpenRead("awq_g128.scales"))){
   while(r.BaseStream.Position<r.BaseStream.Length){
    string k=r.ReadString();var a=new float[r.ReadInt32()];
    for(int j=0;j<a.Length;j++)a[j]=r.ReadSingle();
    scales[k]=a;
   }
  }
  byte[] img=new byte[252357120];
  int pos=25*65536;
  string[] names={"self_attn.v_proj","self_attn.o_proj","mlp.gate_proj","mlp.up_proj","mlp.down_proj"};
  int[] rows={128,896,4864,4864,896};
  void Matrix(string k,int n,int ptr){
   float[] s=scales[k];int m=s.Length;
   for(int i=0;i<m;i++)BitConverter.TryWriteBytes(img.AsSpan(ptr+4*i),checked((int)Math.Round(65536.0/s[i])));
   for(int st=0;st<n;st+=4096){
    int len=Math.Min(n-st,4096)*m;
    var w=Read(k+".weight",st*m,len);
    Parallel.For(0,len/1024,po,t=>{
     int p=pos+t*544;
     for(int g=0;g<8;g++){
      int a=t*1024+g*128,b=a%m;float peak=0;
      for(int j=0;j<128;j++)peak=Math.Max(peak,Math.Abs(w[a+j]*=s[b+j]));
      float sc=peak/7;
      BitConverter.TryWriteBytes(img.AsSpan(p+4*g),checked((int)Math.Round(sc*16777216.0)));
      if(sc==0)continue;
      for(int j=0;j<128;j+=2){
       int lo=(int)MathF.Round(w[a+j]/sc),hi=(int)MathF.Round(w[a+j+1]/sc);
       img[p+32+64*g+j/2]=(byte)((lo&15)|(hi<<4));
      }
     }
    });
    pos+=len/1024*544;
   }
  }
  using(var meta=File.OpenRead("extra.bin"))meta.ReadExactly(img,0,24*65536+3584);
  for(int l=0;l<24;l++){
   int ptr=l*65536;
   for(int j=0;j<5;j++){
    string k="model.layers."+l+"."+names[j];
    Matrix(k,rows[j],ptr);ptr+=4*scales[k].Length;
   }
  }
  Matrix("model.embed_tokens",151936,24*65536+3584);
  if(pos!=img.Length)throw new Exception();
  File.WriteAllBytes("awq.bin",img);
  using var log=new StreamWriter("awq.sum");
  uint sum=0;
  for(int i=0;i<pos;i+=4){
   sum+=BitConverter.ToUInt32(img,i);
   if((i+4)%4194304==0||i+4==pos)log.WriteLine(sum.ToString("X8"));
  }
  f.Close();
 }
}
