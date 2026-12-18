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
  byte[] img=new byte[275753472];
  int pos=25*65536;
  string[] names={"self_attn.v_proj","self_attn.o_proj","mlp.gate_proj","mlp.up_proj","mlp.down_proj"};
  int[] rows={128,896,4864,4864,896};
  void Matrix(string k,int n,int ptr){
   bool wide=k.Contains("v_proj")||k.Contains("o_proj");
   float[] s=scales[k.Replace("q_proj","v_proj").Replace("k_proj","v_proj")];int m=s.Length;
   if(ptr>=0)for(int i=0;i<m;i++)BitConverter.TryWriteBytes(img.AsSpan(ptr+4*i),checked((int)Math.Round(65536.0/s[i])));
   for(int st=0;st<n;st+=4096){
    int len=Math.Min(n-st,4096)*m;
    var w=Read(k+".weight",st*m,len);
    Parallel.For(0,len/1024,po,t=>{
     for(int g=0;g<8;g++){
      int a=t*1024+g*128,b=a%m;float peak=0;
      for(int j=0;j<128;j++)peak=Math.Max(peak,Math.Abs(w[a+j]*=s[b+j]));
      float sc=peak/(wide?127:7);
      for(int half=0;half<(wide?2:1);half++){
       int u=(t*8+g)*(wide?2:1)+half;
       int p=pos+(u/8)*544;
       int scale=checked((int)Math.Round(sc*16777216.0))<< (4*half);
       if(scale<0||scale>=134217728)throw new Exception("scale");
       int zero=wide&&half==0?0:8;
       BitConverter.TryWriteBytes(img.AsSpan(p+4*(u%8)),scale|(zero<<27));
       for(int j=0;j<128;j++){
        int q=sc==0?0:(int)MathF.Round(w[a+j]/sc);
        int v=((q>>(4*half))+zero)&15;
        img[p+32+64*(u%8)+j/2]|=(byte)(v<<((j&1)*4));
       }
      }
     }
    });
    pos+=len/1024*544*(wide?2:1);
   }
  }
  using(var meta=File.OpenRead("extra.bin"))meta.ReadExactly(img,0,24*65536+3584);
  for(int l=0;l<24;l++){
   int ptr=l*65536;
   Matrix("model.layers."+l+".self_attn.q_proj",896,-1);
   Matrix("model.layers."+l+".self_attn.k_proj",128,-1);
   for(int j=0;j<5;j++){
    string k="model.layers."+l+"."+names[j];
    Matrix(k,rows[j],ptr);ptr+=4*scales[k].Length;
   }
  }
  Matrix("model.embed_tokens",151936,24*65536+3584);
  if(pos!=img.Length)throw new Exception();
  File.WriteAllBytes("seq8.bin",img);
  using var log=new StreamWriter("seq8.sum");
  uint sum=0;
  for(int i=0;i<pos;i+=4){
   sum+=BitConverter.ToUInt32(img,i);
   if((i+4)%4194304==0||i+4==pos)log.WriteLine(sum.ToString("X8"));
  }
  f.Close();
 }
}
