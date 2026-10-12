@echo off
cd /d "%~dp0.."
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
call xvlog -sv --define NO_VCD -i rtl-version3 -i sim sim\tb_s2_kernel.v rtl-version3\bf_power_est.v rtl-version3\bf_slnr_div.v rtl-version3\bf_s6_select.v rtl-version3\bf_s2_trial.v rtl-version3\bf_s2_kernel.v
if errorlevel 1 exit /b 1
call xelab tb_s2_kernel -debug typical -snapshot s2snap_v3
if errorlevel 1 exit /b 1
call xsim s2snap_v3 -R
