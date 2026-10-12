@echo off
setlocal
cd /d "%~dp0.."
if not exist sim\saif mkdir sim\saif
if not exist logs mkdir logs
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"

echo ===== S3 xsim+SAIF =====
call xvlog -sv --define NO_VCD -i rtl-version2 -i sim sim\tb_s3_kernel.v rtl-version2\bf_stage3_beamform.v rtl-version2\bf_s3_kernel.v
if errorlevel 1 exit /b 1
call xelab tb_s3_kernel -debug typical -snapshot s3snap
if errorlevel 1 exit /b 1
call xsim s3snap -tclbatch sim/xsim_saif_s3.tcl -onerror quit
if errorlevel 1 exit /b 1

echo ===== S1 xsim+SAIF =====
call xvlog -sv --define NO_VCD -i rtl-version2 -i sim sim\tb_s1_kernel.v rtl-version2\bf_addtree8.v rtl-version2\bf_cmac_pe.v rtl-version2\bf_hf_core.v rtl-version2\bf_s1_kernel.v
if errorlevel 1 exit /b 1
call xelab tb_s1_kernel -debug typical -snapshot s1snap
if errorlevel 1 exit /b 1
call xsim s1snap -tclbatch sim/xsim_saif_s1.tcl -onerror quit
if errorlevel 1 exit /b 1

echo ===== S2 xsim+SAIF =====
call xvlog -sv --define NO_VCD -i rtl-version2 -i sim sim\tb_s2_kernel.v rtl-version2\bf_power_est.v rtl-version2\bf_slnr_div.v rtl-version2\bf_s6_select.v rtl-version2\bf_s2_kernel.v
if errorlevel 1 exit /b 1
call xelab tb_s2_kernel -debug typical -snapshot s2snap
if errorlevel 1 exit /b 1
call xsim s2snap -tclbatch sim/xsim_saif_s2.tcl -onerror quit
if errorlevel 1 exit /b 1

echo ===== FULL xsim+SAIF =====
call xvlog -sv --define NO_VCD -i rtl-version2 -i sim sim\tb_bf_top.v rtl-version2\bf_addtree8.v rtl-version2\bf_cmac_pe.v rtl-version2\bf_hf_core.v rtl-version2\bf_s1_kernel.v rtl-version2\bf_power_est.v rtl-version2\bf_slnr_div.v rtl-version2\bf_s6_select.v rtl-version2\bf_s2_kernel.v rtl-version2\bf_stage3_beamform.v rtl-version2\bf_s3_kernel.v rtl-version2\bf_top.v
if errorlevel 1 exit /b 1
call xelab tb_bf_top -debug typical -snapshot topsnap
if errorlevel 1 exit /b 1
call xsim topsnap -tclbatch sim/xsim_saif_full.tcl -onerror quit
if errorlevel 1 exit /b 1

echo ===== read_saif on routed dcp =====
call vivado -mode batch -notrace -source tcl\read_saif_power.tcl -tclargs S3 -log logs\saif_S3.log -journal logs\saif_S3.jou
call vivado -mode batch -notrace -source tcl\read_saif_power.tcl -tclargs S1 -log logs\saif_S1.log -journal logs\saif_S1.jou
call vivado -mode batch -notrace -source tcl\read_saif_power.tcl -tclargs S2 -log logs\saif_S2.log -journal logs\saif_S2.jou
call vivado -mode batch -notrace -source tcl\read_saif_power.tcl -tclargs FULL -log logs\saif_FULL.log -journal logs\saif_FULL.jou
echo SIM_SAIF_ALL_DONE
