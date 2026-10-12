@echo off
REM v4.1 RTL waveform in xsim GUI. Default FULL. Pass S2 for stage-2 kernel.
REM Does not touch ooc_* checkpoints. Not post-impl timing sim.
cd /d "%~dp0.."
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
set RTL=rtl-version4.1
set DEF=--define NO_VCD --define SKIP_V2_GOLD
set MODE=FULL
if /I "%~1"=="S2" set MODE=S2

if "%MODE%"=="S2" (
  echo ===== V4.1 S2 xsim GUI =====
  call xvlog %DEF% -i %RTL% -i sim sim\tb_s2_kernel.v %RTL%\bf_power_est.v %RTL%\bf_imp_frac_cmp.v %RTL%\bf_imp_log2.v %RTL%\bf_imp_scan8.v %RTL%\bf_imp_top8_pack.v %RTL%\bf_imp_assign_par.v %RTL%\bf_s2_kernel.v
  if errorlevel 1 exit /b 1
  call xelab tb_s2_kernel -debug typical -snapshot s2snap_v41
  if errorlevel 1 exit /b 1
  echo Add wave: start done busy users_flat codes_flat
  echo Then Run All. Expect ~89.93 us start-to-done.
  xsim s2snap_v41 -gui
) else (
  echo ===== V4.1 FULL xsim GUI =====
  call xvlog %DEF% -i %RTL% -i sim sim\tb_bf_top.v %RTL%\bf_power_est.v %RTL%\bf_imp_frac_cmp.v %RTL%\bf_imp_log2.v %RTL%\bf_imp_scan8.v %RTL%\bf_imp_top8_pack.v %RTL%\bf_imp_assign_par.v %RTL%\bf_s2_kernel.v %RTL%\bf_addtree8.v %RTL%\bf_cmac_pe.v %RTL%\bf_hf_core.v %RTL%\bf_s1_kernel.v %RTL%\bf_stage3_beamform.v %RTL%\bf_s3_kernel.v %RTL%\bf_top.v
  if errorlevel 1 exit /b 1
  call xelab tb_bf_top -debug typical -snapshot topsnap_v41
  if errorlevel 1 exit /b 1
  echo Add wave: start done busy users_flat codes_flat y_valid
  echo Then Run All. Expect ~104.20 us start-to-done, then 8 y_valid.
  xsim topsnap_v41 -gui
)
