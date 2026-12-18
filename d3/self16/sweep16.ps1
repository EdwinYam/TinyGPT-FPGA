$ErrorActionPreference='Stop'
$s=Get-Content Sweep.cs -Raw
$s=$s.Substring(0,$s.IndexOf('  File.WriteAllText("summary.csv"'))+@"
  test=test.Concat(File.ReadLines("holdout/awq_g128.csv").Skip(1).Select(l=>int.Parse(l.Split(',')[0]))).ToArray();
  var a=new float[test.Length][];int t=0;
  foreach(var path in new[]{"bf.logits","holdout/bf.logits"}){
   using var r=new BinaryReader(File.OpenRead(path));
   while(r.BaseStream.Position<r.BaseStream.Length){
    var b=new float[151936];Buffer.BlockCopy(r.ReadBytes(151936*4),0,b,0,151936*4);a[t++]=b;
   }
  }
  using(var r=new BinaryReader(File.OpenRead("awq_g128.scales"))){
   while(r.BaseStream.Position<r.BaseStream.Length){
    string k=r.ReadString();var v=new float[r.ReadInt32()];
    for(int j=0;j<v.Length;j++)v[j]=r.ReadSingle();scales[k]=v;
   }
  }
  File.WriteAllText("self16/summary.csv","method,top1_count,top5_count,mean_cos,mean_KL\n");
  foreach(string name in new[]{"base","gu22","all22","gu3_22","all3_22","att"}){
   mode="self16/awq_g128_"+name;Score(a,RunOne(test));
  }
  f.Close();
 }
}
"@
$s=$s.Replace('File.AppendAllText("summary.csv"','File.AppendAllText("self16/summary.csv"').Replace('a.Length,127','a.Length,32512').Replace('int bits=mixed&&att?127:7;',@"
  bool sensitive=layer==21||(layer==2&&mode.Contains("3_22"));
  bool wide=mode.EndsWith("_att")?att:sensitive&&!mode.EndsWith("base")&&(mode.Contains("_all")||type=="mlp.gate"||type=="mlp.up");
  int bits=wide?127:7;
"@) -replace 's=awq\?Search.*','s=scales[key];'
Add-Type -TypeDefinition $s -CompilerOptions '/optimize'
[Sweep]::Run("$PWD")
