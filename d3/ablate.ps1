$ErrorActionPreference='Stop'
$src=(Get-Content Official.cs -Raw).Replace('new[]{"A16","A8","I16_H4","A16_H4","A8_H4","A32"}','new[]{"early","late","only22","except22"}').Replace('if(mode.Contains("_A8"))','if((mode.EndsWith("early") && layer<20)||(mode.EndsWith("late") && layer>=20)||(mode.EndsWith("only22") && layer==21)||(mode.EndsWith("except22") && layer!=21))').Replace('else if(mode.Contains("_A16"))','else if(!head)').Replace('mode.Split(''_'')[0]+".csv"','"official/ablation.csv"').Replace('"official/"+name+".csv"','"official/ablation.csv"')
Add-Type -TypeDefinition $src -CompilerOptions '/optimize'
[Official]::Run("$PWD","AWQ")
