@echo off
setlocal
cd /d "%~dp0.."
if not exist sim\saif_v3 mkdir sim\saif_v3
if not exist sim\waves_v3 mkdir sim\waves_v3
if not exist logs mkdir logs
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"

echo ===== V3 S2 xsim SAIF+VCD =====
call xvlog -sv --define NO_VCD -i rtl-version3 -i sim sim\tb_s2_kernel.v rtl-version3\bf_power_est.v rtl-version3\bf_slnr_div.v rtl-version3\bf_s6_select.v rtl-version3\bf_s2_trial.v rtl-version3\bf_s2_kernel.v
if errorlevel 1 exit /b 1
call xelab tb_s2_kernel -debug typical -snapshot s2snap_v3
if errorlevel 1 exit /b 1
call xsim s2snap_v3 -tclbatch sim/xsim_saif_v3_s2.tcl -onerror quit
if errorlevel 1 exit /b 1

echo ===== V3 FULL xsim SAIF+VCD =====
call xvlog -sv --define NO_VCD -i rtl-version3 -i sim sim\tb_bf_top.v rtl-version3\*.v
if errorlevel 1 exit /b 1
call xelab tb_bf_top -debug typical -snapshot topsnap_v3
if errorlevel 1 exit /b 1
call xsim topsnap_v3 -tclbatch sim/xsim_saif_v3_full.tcl -onerror quit
if errorlevel 1 exit /b 1
echo V3_SIM_SAIF_DONE
