@echo off
REM Open v3 FULL routed.dcp in Vivado GUI (OOC, no bitstream, do not overwrite ooc_*).
cd /d "%~dp0.."
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
start "" vivado -mode gui -source tcl\open_v3_gui_dcp.tcl -log logs\gui_v3_dcp.log -journal logs\gui_v3_dcp.jou
