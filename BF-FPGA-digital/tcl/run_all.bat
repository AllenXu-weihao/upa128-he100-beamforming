@echo off
setlocal
cd /d "%~dp0.."
if not exist logs mkdir logs
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
vivado -mode batch -notrace -source "%~dp0run_all_ooc.tcl" -log "logs\vivado_all.log" -journal "logs\vivado_all.jou"
echo EXITCODE=%ERRORLEVEL%
