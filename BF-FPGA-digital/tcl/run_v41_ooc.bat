@echo off
cd /d "%~dp0.."
if not exist logs mkdir logs
if not exist vivado\ooc_v41_S2 mkdir vivado\ooc_v41_S2
if not exist vivado\ooc_v41_FULL mkdir vivado\ooc_v41_FULL
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
call vivado -mode batch -notrace -source tcl\run_v41_ooc.tcl -tclargs %1 -log logs\ooc_v41_%1.log -journal logs\ooc_v41_%1.jou
