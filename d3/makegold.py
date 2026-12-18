from pathlib import Path
s=Path("Golden24.cs").read_text().replace("Golden24","GoldenAwq").replace("gold24_","agold_").replace("final24_","afinal_")
s=s.replace('static Dictionary<string,string[]> layout;', 'static int offset,page;')
s=s.replace('static void Quant(int[] x){','''static void Quant(int[] x,int p=0){
  for(int j=0;j<x.Length;j++){
   long factor=BitConverter.ToInt32(packed,page+4*(p+j));
   x[j]=checked((int)(x[j]*factor>>16));
  }''')
s=s[:s.index('  var t=layout')] + '''  int rows=bias?128:key=="model.embed_tokens"?151936:key.Contains("gate_proj")||key.Contains("up_proj")?4864:896;
  int[] y=bias?Load(key+".bias"):new int[rows];
  int group=0;
  for(int r=0;r<rows;r++){
   long acc=0;
   for(int k=0;k<weights.Length;k+=128){
    int sc=BitConverter.ToInt32(packed,offset+group*4);
    int ptr=offset+32+group*64;
    int dot=0;
    for(int i=k;i<k+128;i+=2){
     int v=packed[ptr++];dot+=(((v&15)^8)-8)*weights[i]+(((v>>4)^8)-8)*weights[i+1];
    }
    acc+=(long)dot*sc;
    if(++group==8){offset+=544;group=0;}
   }
   int pre=checked((int)(acc>>8));
''' +s[s.index('   y[r]=checked'):]
s=s.replace('  for(int l=0;l<24;l++){','  offset=25*65536;\n  for(int l=0;l<24;l++){\n   page=l*65536;').replace('Quant(att)','Quant(att,896)').replace('Quant(Norm(x,prefix+"post_attention_layernorm.weight"));','var post=Norm(x,prefix+"post_attention_layernorm.weight");Quant(post.ToArray(),2688);').replace(';var u=Mat',';Quant(post,1792);var u=Mat').replace('Quant(g);','Quant(g,3584);').replace('Quant(norm);','page=24*65536;Quant(norm,896);')
s=s.replace('  log.WriteLine($"{token}', '''  if(offset!=packed.Length)throw new Exception();
  using(var file=new BinaryWriter(File.Create("ascores_"+id+".bin")))foreach(int v in scores)file.Write(v);
  log.WriteLine($"{token}''')
s=s[:s.index('  packed=File')]+'  packed=File.ReadAllBytes("awq.bin");\n'+s[s.index('  sig=File'):]
Path("GoldenAwq.cs").write_text(s)

