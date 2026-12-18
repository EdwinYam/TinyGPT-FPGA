$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
$url="https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/main/model.safetensors"
function FetchRange($a,$n,$file){
 curl.exe -fsSL --retry 2 -r "$a-$($a+$n-1)" $url -o $file
 if ($LASTEXITCODE -or (Get-Item $file).Length -ne $n){throw "Range failed"}
}
FetchRange 0 100000 header.bin
$b=[IO.File]::ReadAllBytes("$PWD/header.bin")
$n=[BitConverter]::ToInt32($b,0)
$t=([Text.Encoding]::UTF8.GetString($b,8,$n)|ConvertFrom-Json).'model.layers.0.self_attn.q_proj.weight'
if($t.dtype -ne "BF16" -or ($t.shape -join ',') -ne '896,896'){throw 'unexpected shape'}
FetchRange ($n+8+$t.data_offsets[0]) (896*896*2) q.bin
Add-Type @"
using System;
using System.IO;
public class PackQ {
 public static void Run(string path){
 var b=File.ReadAllBytes(path+"/q.bin");
 using(var bin=new BinaryWriter(File.Create(path+"/weights.bin")))
 using(var w=new StreamWriter(path+"/weights.hex"))
 using(var s=new StreamWriter(path+"/scale.hex"))
 using(var g=new StreamWriter(path+"/reference.hex")){
 for(int r=0;r<896;r++){
 double peak=0;
 double[] row=new double[896];
 for(int i=0;i<896;i++){
 row[i]=BitConverter.Int32BitsToSingle(BitConverter.ToUInt16(b,2*(896*r+i))<<16);
 peak=Math.Max(peak,Math.Abs(row[i]));
 }
 if(peak==0 || !double.IsFinite(peak))throw new Exception("invalid row");
 int sum=0;
 s.WriteLine(((int)Math.Round(peak/7*16777216)).ToString("X8"));
 for(int i=0;i<896;i+=8){
 uint packed=0;
 for(int j=0;j<8;j++){
 int q=(int)Math.Round(row[i+j]*7/peak);
 packed|=(uint)(q&15)<<(4*j);
 sum+=q*(((i+j)*73+19)%256-128);
 }
 bin.Write(packed);
 w.WriteLine(packed.ToString("X8"));
 }
 g.WriteLine(sum.ToString("X8"));
 }
 }
 }
}
"@
[PackQ]::Run("$PWD")

