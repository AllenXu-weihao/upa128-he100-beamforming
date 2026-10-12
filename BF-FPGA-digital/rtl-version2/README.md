# rtl-version2

自检 #1 三项已在 RTL 落地（相对冻结的 version1）：

1. `bf_slnr_div`：`NW = SW = 48`
2. `bf_s2_kernel`：`ST_FILL` 只写 `p_mem`/`rowmax`；选出 K=8 后再 `ST_COLSUM`
3. `swap_pass=1`：`ST_EVAL` / `ST_PICK` / `ST_POSINIT`，复用 256 除法器 + `bf_s6_select`

分数比较用 $\prod_k(2^{16}+m_k)$，与 $\sum\log_2(1+m/q)$ 同序。

流程图：[../rtl_flow2&3/13_s2_v2.md](../rtl_flow2&3/13_s2_v2.md)。版本1 整片图仍在 `../rtl_flow/`。

OOC：`tcl/rtl_ver.tcl` 已指向 `rtl-version2`。仿真期望：`sim/tb2_expected_v2.vh`（`sw/gen_tb2_v2_expected.py`）。

OOC（2026-09-11）已跑完：[[../docs/V2_OOC报告]]。检查点与 rpt 在 `../vivado/ooc_*`。v1 报告仍在 `../../bf_ooc_100mhz/vivado/`。
