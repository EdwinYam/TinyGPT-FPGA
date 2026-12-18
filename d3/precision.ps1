Add-Type -Path "$PWD/TestPrecision.cs"
foreach($test in @('1,7,1','4,7,1','7,7,0.75','7,127,1','7,7,2.7')){
 $v=$test.Split(',')
 [TestPrecision]::mode=$v[0]; [TestPrecision]::bits=$v[1]; [TestPrecision]::clip=$v[2]
 "TEST $test"
 [TestPrecision]::Run("$PWD",@(9707,785,13048,3838,12522))
}
