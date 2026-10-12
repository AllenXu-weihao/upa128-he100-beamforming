# rtl-version3

从 version2 拷出后只改阶段2 吞吐。**不要改 version2**。

金标：`SWAP_PASS=1`，`sim/tb2_expected_v2.vh`。

已做：

1. `bf_s6_select`：`BF_S6_NCOL=8`
2. `bf_s2_trial`：COLSUM 一拍加 8 人
3. `bf_s2_kernel`：**2 套** trial（`BF_NTRIAL=2`）

8 套：仿真过、place LUT 超片。4 套：仿真过、place 成功，布线拥堵 7、布局后 WNS −4.3 ns，未出最终报告即停，改跑 2 套。

`tb_s2_kernel`：PASS，**69754** 拍 ≈ **0.698 ms** ≈ **1433 帧/s**。流程图：[../rtl_flow2&3/14_s2_v3.md](../rtl_flow2&3/14_s2_v3.md)。

S2 OOC：`tcl\run_v3_ooc.bat S2` → `vivado/ooc_v3_S2`（勿覆盖 `vivado/ooc_*`）。

仿真：`sim\run_xsim_v3.bat`、`sim\run_xsim_top_v3.bat`。  
`tcl/rtl_ver.tcl` 先保持 `rtl-version2`。
