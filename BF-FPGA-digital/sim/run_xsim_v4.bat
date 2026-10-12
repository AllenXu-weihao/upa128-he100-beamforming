@echo off
cd /d "%~dp0.."
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
call xvlog --define NO_VCD -i rtl-version4 -i sim sim\tb_s2_kernel.v rtl-version4\bf_power_est.v rtl-version4\bf_imp_frac_cmp.v rtl-version4\bf_imp_log2.v rtl-version4\bf_imp_scan8.v rtl-version4\bf_imp_top8_pack.v rtl-version4\bf_imp_assign_par.v rtl-version4\bf_s2_kernel.v
if errorlevel 1 exit /b 1
call xelab tb_s2_kernel -debug typical -snapshot s2snap_v4
if errorlevel 1 exit /b 1
echo V4_XELAB_OK
