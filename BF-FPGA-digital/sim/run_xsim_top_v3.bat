@echo off
cd /d "%~dp0.."
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
call xvlog -sv --define NO_VCD -i rtl-version3 -i sim sim\tb_bf_top.v rtl-version3\*.v
if errorlevel 1 exit /b 1
call xelab tb_bf_top -debug typical -snapshot topsnap_v3
if errorlevel 1 exit /b 1
call xsim topsnap_v3 -R
