$ErrorActionPreference='Stop'
$src=(Get-Content Official.cs -Raw).Replace('  bool packed=mode.EndsWith("_H4");',@"
  if(layer==21&&!head){
   double zero=0,total=0,err=0,energy=0;var peaks=new List<double>();
   foreach(var row in x){
    double max=row.Max(a=>Math.Abs(a));double ss=0;
    foreach(double a in row){
     double q=Math.Round(a*127/max);if(q==0)zero++;total++;ss+=a*a;
     double e=q*max/127-a;err+=e*e;
    }
    energy+=ss;peaks.Add(max/Math.Sqrt(ss/m));
   }
   File.AppendAllText("official/outlier.csv",type+","+peaks.Average()+","+zero/total+","+Math.Sqrt(err/energy)+Environment.NewLine);
  }
  bool packed=mode.EndsWith("_H4");
"@).Replace('public partial class Official{',@"
public partial class Official{
 public static void Stats(string root){
  Directory.SetCurrentDirectory(root);
  int[] ids=test.Concat(File.ReadLines("holdout/awq_g128.csv").Skip(1).Select(l=>int.Parse(l.Split(',')[0]))).ToArray();
  File.WriteAllText("official/outlier.csv","projection,mean_absmax_over_rms,zero_fraction,relative_l2"+Environment.NewLine);
  mode="AWQ_A16"; Open("AWQ");RunOne(ids);f.Close();
 }
"@).Replace('return P(Norm(x,"model.norm.weight"),"head",151936);','return x;')
Add-Type -TypeDefinition $src -CompilerOptions '/optimize'
[Official]::Stats("$PWD")
Get-Content official/outlier.csv
