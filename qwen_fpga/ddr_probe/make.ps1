[xml]$x=Get-Content 'tools/upds/$R0/DE1-SoC/DE1-SoC_Computer/verilog/Computer_System.qsys' -Raw
$h=$x.SelectSingleNode('//module[@kind="altera_hps"]')
$h.SetAttribute('version','20.1')
@{F2SDRAM_Type='Avalon-MM Bidirectional';F2SDRAM_Width='256';F2S_Width='0';S2F_Width='0';LWH2F_Enable='false';F2SINTERRUPT_Enable='false'}.GetEnumerator() | ForEach-Object {$h.SelectSingleNode("parameter[@name='$($_.Key)']").SetAttribute('value',$_.Value)}
@(
'<system name="memsys">
<parameter name="device" value="5CSEMA5F31C6"/>
<parameter name="deviceFamily" value="Cyclone V"/>
<interface name="memory" internal="ARM_A9_HPS.memory" type="conduit" dir="end"/>
<interface name="hps_io" internal="ARM_A9_HPS.hps_io" type="conduit" dir="end"/>
<interface name="ddrclk" internal="ARM_A9_HPS.f2h_sdram0_clock" type="clock" dir="end"/>
<interface name="ram" internal="ARM_A9_HPS.f2h_sdram0_data" type="avalon" dir="end"/>'
$h.OuterXml
'</system>') | Set-Content memsys.qsys


