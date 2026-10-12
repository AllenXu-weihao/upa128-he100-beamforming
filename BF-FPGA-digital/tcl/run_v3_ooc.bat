@echo off
cd /d "%~dp0.."
if not exist logs mkdir logs
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
call vivado -mode batch -notrace -source tcl\run_v3_ooc.tcl -tclargs %1 -log logs\ooc_v3_%1.log -journal logs\ooc_v3_%1.jou
