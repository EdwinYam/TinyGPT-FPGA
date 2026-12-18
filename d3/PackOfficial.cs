public partial class Official{
 public static void Pack(string root){
  Directory.SetCurrentDirectory(root);Open("AWQ");mode="AWQ_I16_H4";
  image=new byte[252357120];pos=25*65536;
  void Meta(string k,int offset){
   foreach(float v in Read(k)){Put(offset,checked((int)Math.Round(v*65536.0)));offset+=4;}
  }
  for(int l=0;l<24;l++){
   pre="model.layers."+l+".";
   Meta(pre+"input_layernorm.weight",65536*l+51200);
   Meta(pre+"post_attention_layernorm.weight",65536*l+54784);
   Meta(pre+"self_attn.v_proj.bias",65536*l+63488);
  }
  Meta("model.norm.weight",24*65536);
  RunOne(new[]{9707});
  if(pos!=image.Length)throw new Exception();
  File.WriteAllBytes("off16.bin",image);
  using var log=new StreamWriter("off16.sum");uint sum=0;
  for(int i=0;i<pos;i+=4){
   sum+=BitConverter.ToUInt32(image,i);
   if((i+4)%4194304==0||i+4==pos)log.WriteLine(sum.ToString("X8"));
  }
  f.Close();
 }
}
