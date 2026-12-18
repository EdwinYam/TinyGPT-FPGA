$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
Add-Type -TypeDefinition @"
using System;
using System.IO;
using System.Text.Json;
using System.Linq;
public static class PackAll {
 public static void Run(string root){
 Directory.SetCurrentDirectory(root);
 using var f=new BinaryReader(File.OpenRead("model.safetensors"));
 int size=(int)f.ReadInt64();
 var ts=JsonDocument.Parse(f.ReadBytes(size)).RootElement.EnumerateObject().Where(t=>t.Name!="__metadata__").ToArray();
 int off=size+8;
 if(f.BaseStream.Length!=off+988065536L)throw new Exception("length");
 using var index=new StreamWriter("layout.txt");
 using var packed=new BinaryWriter(File.Create("qwen.bin"));
 using var scales=new BinaryWriter(File.Create("scales.bin"));
 using var gold=new BinaryWriter(File.Create("gold.bin"));
 using var act=new BinaryWriter(File.Create("act.bin"));
 for(int i=0;i<4864;i++)act.Write((byte)(i*73+19-128));
 foreach(int width in new int[]{896,4864,0}){
 foreach(var t in ts){
 var s=t.Value.GetProperty("shape");
 int cols=s.GetArrayLength()==2?s[1].GetInt32():0;
 if(cols!=width)continue;
 if(t.Value.GetProperty("dtype").GetString()!="BF16")throw new Exception("dtype");
 int rows=s[0].GetInt32();
 f.BaseStream.Position=off+t.Value.GetProperty("data_offsets")[0].GetInt64();
 index.WriteLine(t.Name+" "+packed.BaseStream.Position+" "+rows+" "+cols+" "+gold.BaseStream.Position);
 if(cols==0){packed.Write(f.ReadBytes(rows*2));continue;}
 byte[] bytes=new byte[cols*2], w=new byte[cols/2];
 double[] row=new double[cols];
 for(int r=0;r<rows;r++){
 f.BaseStream.ReadExactly(bytes);
 double peak=0;
 for(int i=0;i<cols;i++){
 double a=BitConverter.Int32BitsToSingle(BitConverter.ToUInt16(bytes,i*2)<<16);
 row[i]=a;peak=Math.Max(peak,Math.Abs(a));
 }
 if(!double.IsFinite(peak))throw new Exception("weight");
 scales.Write((float)(peak/7));
 int sum=0;
 for(int i=0;i<cols;i++){
 int q=peak==0?0:(int)Math.Round(row[i]*7/peak);
 sum+=q*(((i*73+19)&255)-128);
 if((i&1)==0)w[i/2]=(byte)(q&15);else w[i/2]|=(byte)(q<<4);
 }
 gold.Write(sum);packed.Write(w);
 }
 }
 Console.WriteLine(width+" bytes="+packed.BaseStream.Position+" rows="+gold.BaseStream.Position/4);
 }
 scales.Flush();
 index.WriteLine("scales "+packed.BaseStream.Position);
 scales.BaseStream.Position=0;
 scales.BaseStream.CopyTo(packed.BaseStream);
 while(packed.BaseStream.Position%32!=0)packed.Write((byte)0);
 packed.Flush();
 packed.BaseStream.Position=0;
 uint sum32=0;
 using var sums=new StreamWriter("sums.txt");
 byte[] chunk=new byte[4194304];
 for(int k=0;;k++){
 int len=packed.BaseStream.ReadAtLeast(chunk,chunk.Length,false);
 if(len==0)break;
 for(int j=0;j<len;j+=4)sum32=unchecked(sum32+BitConverter.ToUInt32(chunk,j));
 sums.WriteLine(sum32.ToString("X8"));
 }
 Console.WriteLine("full="+packed.BaseStream.Length);
 }
}
"@ -ReferencedAssemblies System.Text.Json,System.Linq,System.Console,System.Memory,System.Collections
[PackAll]::Run("$PWD")
