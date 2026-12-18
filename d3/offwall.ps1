$ErrorActionPreference='Stop'
$q='C:/intelFPGA_lite/20.1/quartus'
& "$q/sopc_builder/bin/system-console.exe" --script=off16wall.tcl *> off16wall.log
$total=(Select-String '^TOTAL ' off16wall.log).Line.Split(' ')
$rows=(Select-String '^WALL ' off16wall.log).Line
if($total[1] -ne 100 -or $rows.Count -ne 100){throw 'incomplete wall benchmark'}
foreach($row in $rows){
 $id,$pred,$ms=$row.Substring(5).Split(',')
 if($pred -ne (Get-Content "official/gold_$id.txt" -Tail 1).Split(' ')[0]){throw "wall mismatch $row"}
}
"100 requests $($total[2]) ms rate $(100000/[int]$total[2])"

