@echo off
REM Open version-2 full-chip OOC project in Vivado GUI (no bitstream).
cd /d "%~dp0.."
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
if not exist vivado\gui_v2_full\bf_v2_ooc.xpr (
  echo Creating project...
  call vivado -mode batch -notrace -source tcl\create_gui_project.tcl -log logs\create_gui.log -journal logs\create_gui.jou
)
start "" vivado vivado\gui_v2_full\bf_v2_ooc.xpr
