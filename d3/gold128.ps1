param([int]$Seed=9707)
$ErrorActionPreference='Stop'
$s=(Get-Content GoldenFast.cs -Raw).Replace('fast/','kv128/').Replace('fast8.bin','D:/Qwen535/mlp/outgptq.bin').Replace('[24,8,128]','[24,128,128]').Replace('Math.Clamp(ex.Sum()>>8,256,2047)','Math.Clamp(ex.Sum()>>8,256,pos<8?2047:32768)').Replace('int id=9707;', "int id=$Seed;").Replace('i<8;i++){id=Test','i<128;i++){id=Test').Replace('if(id>=151643)break;','')
$s=$s.Substring(0,$s.IndexOf('  int line=0;'))+@'
  using var trace=new BinaryWriter(File.Create("kv128/kv.bin"));
  for(int l=0;l<24;l++) for(int p=0;p<128;p++) for(int j=0;j<128;j++){
   trace.Write(kc[l,p,j]);trace.Write(vc[l,p,j]);
  }
  src.Close(); }}
'@
Add-Type -TypeDefinition $s -CompilerOptions '/optimize'
[GoldenFast]::Run("$PWD",[int[]]@())

