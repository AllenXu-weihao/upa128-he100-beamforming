# rtl-version4

IMP Top-8 / M=3 调度。**不要改 version2 / version3**，也**不要覆盖** `vivado/ooc_*` 或 `vivado/ooc_v3_*`。

阶段1 / 阶段3 从 version3 拷出（仍是 8bit 信道 × 4bit 码本 MAC）。阶段2 换成无除法：16×8 便签本、`scan8` 一拍比 8 个码字、交叉相乘、log2 ROM。

`tcl/rtl_ver.tcl` 保持 `rtl-version2`。本树阶段2 布局 WNS −7.685 ns，后台布线已停；拆拍改到 **`rtl-version4.1`**，OOC 写 `vivado/ooc_v41_*`。

## 目录（自建，不复用旧 run）

| 路径 | 用途 |
|------|------|
| `rtl-version4/` | 本树 RTL |
| `vivado/ooc_v4_S2/` | 阶段2 OOC 报告 / dcp |
| `vivado/ooc_v4_FULL/` | 整片 OOC 报告 / dcp |
| `logs/ooc_v4_*.log` | Vivado 批日志 |
| `tcl/run_v4_ooc.tcl` | 综合 + 布局 + 布线（VU13P-3，100 MHz，OOC） |
| `tcl/open_gui_v4.bat` | 打开 `routed.dcp` |

## 怎么跑

```
tcl\run_v4_ooc.bat S2
tcl\run_v4_ooc.bat FULL
tcl\open_gui_v4.bat
tcl\open_gui_v4.bat FULL
```

器件：`xcvu13p-fhga2104-3-e`。约束：`constr/ooc_clk_100mhz.xdc`。Vivado 2018.3。

编译检查（不必对上 v2 金标人和码）：`sim\run_xsim_v4.bat`

## OOC 读哪些文件

阶段2：`bf_power_est`、`bf_imp_frac_cmp`、`bf_imp_log2`、`bf_imp_scan8`、`bf_imp_top8_pack`、`bf_imp_assign_par`、`bf_s2_kernel`。

不读：`bf_imp_assign.v`、`bf_imp_s2.v`（草稿）、`bf_slnr_div`（v4 不用除法器）。

## 和金标的关系

旧 Python 用户/码字金标（`7 2 11 9 ...`）属于 version2/3。v4 是另一套调度，人选可以不同。算法对照在 `gold/upa128_imp/`。
