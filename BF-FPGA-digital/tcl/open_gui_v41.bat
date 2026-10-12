@echo off
REM Open v4.1 routed.dcp. Default S2. Pass FULL as arg for whole chip.
cd /d "%~dp0.."
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
start "" vivado -mode gui -source tcl\open_v41_gui_dcp.tcl -tclargs %1 -log logs\gui_v41_dcp.log -journal logs\gui_v41_dcp.jou
