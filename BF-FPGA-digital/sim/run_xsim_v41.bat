@echo off
cd /d "%~dp0.."
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
call xvlog --define NO_VCD --define SKIP_V2_GOLD -i rtl-version4.1 -i sim sim\tb_s2_kernel.v rtl-version4.1\bf_power_est.v rtl-version4.1\bf_imp_frac_cmp.v rtl-version4.1\bf_imp_log2.v rtl-version4.1\bf_imp_scan8.v rtl-version4.1\bf_imp_top8_pack.v rtl-version4.1\bf_imp_assign_par.v rtl-version4.1\bf_s2_kernel.v
if errorlevel 1 exit /b 1
call xelab tb_s2_kernel -debug typical -snapshot s2snap_v41
if errorlevel 1 exit /b 1
call xsim s2snap_v41 -tclbatch sim/xsim_runall.tcl -onerror quit
if errorlevel 1 exit /b 1
echo V41_XELAB_OK
