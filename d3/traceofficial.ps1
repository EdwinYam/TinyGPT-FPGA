$ErrorActionPreference='Stop'
$src=Get-Content Official.cs -Raw
$src=$src.Replace('public partial class Official{',@"
public partial class Official{
 static float[][][] reference=new float[24][][];
 static void Trace(float[][] x){
  if(mode=="BF32"){reference[layer]=x.Select(a=>a.ToArray()).ToArray();return;}
  double dot=0,ss=0,yy=0;
  for(int t=0;t<x.Length;t++)for(int j=0;j<896;j++){
   double a=x[t][j],b=reference[layer][t][j];dot+=a*b;ss+=b*b;yy+=a*a;
  }
  File.AppendAllText("official/trace.csv",mode+","+(layer+1)+","+Math.Sqrt(Math.Max(0,(ss+yy-2*dot)/ss))+","+dot/Math.Sqrt(ss*yy)+Environment.NewLine);
 }
 public static void TraceRun(string root){
  Directory.SetCurrentDirectory(root);
  int[] ids=test.Concat(File.ReadLines("holdout/awq_g128.csv").Skip(1).Select(l=>int.Parse(l.Split(',')[0]))).ToArray();
  File.WriteAllText("official/trace.csv","mode,layer,relative_l2,cosine"+Environment.NewLine);
  foreach(string name in new[]{"BF32","BF16_A8","GPTQ-Int4_A16","AWQ_A16","AWQ_A8"}){
   mode=name;Open(name.Split('_')[0]);RunOne(ids);f.Close();
  }
 }
"@).Replace('x[t][j]+=d[t][j];','x[t][j]+=d[t][j]; Trace(x);').Replace('return P(Norm(x,"model.norm.weight"),"head",151936);','return x;')
Add-Type -TypeDefinition $src -CompilerOptions '/optimize'
[Official]::TraceRun("$PWD")
