@echo off
setlocal
cd /d "%~dp0.."
if not exist logs mkdir logs
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
set RTL=rtl-version4.1
set DEF=--define NO_VCD --define SKIP_V2_GOLD

echo ===== V4.1 S2 RTL xsim (cycle count, no v2 gold) =====
call xvlog %DEF% -i %RTL% -i sim sim\tb_s2_kernel.v %RTL%\bf_power_est.v %RTL%\bf_imp_frac_cmp.v %RTL%\bf_imp_log2.v %RTL%\bf_imp_scan8.v %RTL%\bf_imp_top8_pack.v %RTL%\bf_imp_assign_par.v %RTL%\bf_s2_kernel.v
if errorlevel 1 exit /b 1
call xelab tb_s2_kernel -debug typical -snapshot s2snap_v41
if errorlevel 1 exit /b 1
call xsim s2snap_v41 -tclbatch sim/xsim_runall.tcl -onerror quit
if errorlevel 1 exit /b 1

echo ===== V4.1 FULL RTL xsim (cycle count + S3 vs codes_flat) =====
call xvlog %DEF% -i %RTL% -i sim sim\tb_bf_top.v %RTL%\bf_power_est.v %RTL%\bf_imp_frac_cmp.v %RTL%\bf_imp_log2.v %RTL%\bf_imp_scan8.v %RTL%\bf_imp_top8_pack.v %RTL%\bf_imp_assign_par.v %RTL%\bf_s2_kernel.v %RTL%\bf_addtree8.v %RTL%\bf_cmac_pe.v %RTL%\bf_hf_core.v %RTL%\bf_s1_kernel.v %RTL%\bf_stage3_beamform.v %RTL%\bf_s3_kernel.v %RTL%\bf_top.v
if errorlevel 1 exit /b 1
call xelab tb_bf_top -debug typical -snapshot topsnap_v41
if errorlevel 1 exit /b 1
call xsim topsnap_v41 -tclbatch sim/xsim_runall.tcl -onerror quit
if errorlevel 1 exit /b 1
echo V41_RTL_SIM_DONE
