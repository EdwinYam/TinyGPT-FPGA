$ErrorActionPreference='Stop'
$ids=[int[]]@(131424,1372,38757,67542,31829,10617,47656,107742,111368,19392,136465,25077,98869,62834,117070,40400,79996,128135,76999,76342,97940,43351,36855,18281,54310,101965,91100,43531,5348,32355,135187,128559,18762,54031,22525,37373,56712,140807,254,92639,91904,116645,57084,27721,67095,82610,30979,22329,123732,2257,17351,9272,48830,121517,46775,44840,71118,73420,109160,45437,120896,91419,132298,91829)
New-Item -ItemType Directory -Force holdout|Out-Null
$src=(Get-Content Sweep.cs -Raw).Replace('../qwen_fpga/','../../qwen_fpga/').Replace('mode="bf";','test=new int[]{'+($ids -join ',')+'};if(test.Intersect(cal.Concat(new int[]{'+((Import-Csv awq_g128.csv).id -join ',')+'})).Any())throw new Exception("overlap");mode="bf";')
Add-Type -TypeDefinition $src -CompilerOptions '/optimize'
[Sweep]::Run("$PWD/holdout")
Get-Content holdout/summary.csv
