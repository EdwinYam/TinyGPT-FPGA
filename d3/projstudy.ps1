$ErrorActionPreference='Stop'
$src=(Get-Content Official.cs -Raw).Replace('new[]{"A16","A8","I16_H4","A16_H4","A8_H4","A32"}','new[]{"v","o","gate","up","down"}').Replace('if(mode.Contains("_A8"))','if(layer==21 && mode.EndsWith("_"+type.Split(''.'').Last()))').Replace('else if(mode.Contains("_A16"))','else if(!head)').Replace('mode.Split(''_'')[0]+".csv"','"official/projections.csv"').Replace('"official/"+name+".csv"','"official/projections.csv"')
Add-Type -TypeDefinition $src -CompilerOptions '/optimize'
[Official]::Run("$PWD","AWQ")
