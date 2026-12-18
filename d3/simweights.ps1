Add-Type @"
using System;
using System.IO;
public class SimWeights {
public static void Run(string root){
using(var file=File.OpenRead(root+"/../qwen_fpga/qwen.bin"))
using(var w=new StreamWriter(root+"/simweights.hex")){
var b=new byte[32];
foreach(int start in new int[]{68067328,194682880}){
file.Position=start;
for(int i=0;i<(start==68067328?164864:68096);i++){
file.ReadExactly(b);Array.Reverse(b);w.WriteLine(Convert.ToHexString(b));
}
}
}
}}
"@
[SimWeights]::Run("$PWD")
