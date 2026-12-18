$ErrorActionPreference='Stop'
$s=(Get-Content GoldenOfficial.cs -Raw).Replace('static long step;','static long step;static int prev;').Replace('long gain=', 'if(p==3584)peak=Math.Max(peak,prev);prev=peak;long gain=').Replace('official/gold_', 'official/debug_gold_').Replace('official/final_', 'official/debug_final_').Replace('official/scores_', 'official/debug_scores_')
Add-Type -TypeDefinition $s -CompilerOptions '/optimize'
[GoldenOfficial]::Run("$PWD",[int[]]((Import-Csv awq_g128.csv).id+(Import-Csv holdout/awq_g128.csv).id))
