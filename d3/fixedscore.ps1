$ErrorActionPreference='Stop'
$src=(Get-Content Sweep.cs -Raw).Replace('summary.csv','fixed_summary.csv')
Add-Type -CompilerOptions '/optimize' -TypeDefinition ($src+@"
public partial class Sweep{
 public static void FixedScore(string root){
  Directory.SetCurrentDirectory(root);
  using var f=new BinaryReader(File.OpenRead("bf.logits"));
  var a=new float[test.Length][];var b=new float[test.Length][];
  for(int i=0;i<test.Length;i++){
   a[i]=new float[151936];b[i]=new float[151936];
   using var g=new BinaryReader(File.OpenRead("ascores_"+test[i]+".bin"));
   for(int j=0;j<151936;j++){a[i][j]=f.ReadSingle();b[i][j]=g.ReadInt32()/65536f;}
  }
  File.WriteAllText("fixed_summary.csv",File.ReadLines("summary.csv").First()+Environment.NewLine);
  mode="awq_fixed";Score(a,b);
 }
}
"@)
[Sweep]::FixedScore("$PWD")
Get-Content fixed_summary.csv
