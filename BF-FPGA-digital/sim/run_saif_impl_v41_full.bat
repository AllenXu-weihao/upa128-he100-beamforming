@echo off
setlocal
cd /d "%~dp0.."
if not exist sim\saif_v41 mkdir sim\saif_v41
if not exist logs mkdir logs
call "E:\Vivado_2018.3\Vivado\2018.3\settings64.bat"
set GLBL=E:\Vivado_2018.3\Vivado\2018.3\data\verilog\src\glbl.v

echo ===== export post-route funcsim netlist =====
call vivado -mode batch -notrace -source tcl\export_v41_funcsim.tcl -log logs\export_v41_funcsim.log -journal logs\export_v41_funcsim.jou
if errorlevel 1 exit /b 1
if not exist vivado\ooc_v41_FULL\bf_top_funcsim.v (
  echo ERROR missing funcsim netlist
  exit /b 1
)

echo ===== xsim post-impl functional + recursive SAIF =====
call xvlog -sv --define NO_VCD --define BF_FUNCSIM --define SKIP_V2_GOLD -i rtl-version4.1 -i sim sim\tb_bf_top.v vivado\ooc_v41_FULL\bf_top_funcsim.v "%GLBL%"
if errorlevel 1 exit /b 1
call xelab tb_bf_top glbl -debug typical -L unisims_ver -L unimacro_ver -L secureip -snapshot topsnap_v41_impl
if errorlevel 1 exit /b 1
call xsim topsnap_v41_impl -tclbatch sim/xsim_saif_v41_impl_full.tcl -onerror quit
if errorlevel 1 exit /b 1

echo ===== read_saif onto v4.1 FULL checkpoint =====
call vivado -mode batch -notrace -source tcl\read_saif_power_v41.tcl -log logs\saif_v41_FULL_impl.log -journal logs\saif_v41_FULL_impl.jou
if errorlevel 1 exit /b 1
echo V41_IMPL_SAIF_DONE
