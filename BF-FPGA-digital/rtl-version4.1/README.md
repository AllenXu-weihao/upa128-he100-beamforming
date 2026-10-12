# rtl-version4.1

从 `rtl-version4` 拷出后已改 **瓷砖 mux / scan8 拆拍**。算法仍是 IMP Top-8 / M=3，金标仍在 `gold/upa128_imp/`。每人仍看 8 道菜，只是硬件从组合一拍改成流水三拍。

**不要改 version2 / version3 / version4**。**不要覆盖** `vivado/ooc_*`、`ooc_v3_*`、`ooc_v4_*`。

v4 阶段2 布局后最差路径：便签本列号 → 瓷砖 mux → 列和 mux → 分母 → `scan8` 交叉乘 → `best_col` 使能，一拍 17.6 ns。本树切开为：

1. `bf_s2_kernel`：瓷砖 mux 打进 `p_tile_r / col_tile_r / cs_tile_r / elig_tile_r`
2. `bf_imp_scan8` 拍 A：分母 + 界比较 DSP + 第一轮 4 个交叉乘 → 寄存器
3. `bf_imp_scan8` 拍 B：半决赛 / 决赛交叉乘 → 输出寄存器；`assign_par` 的 `ST_TAKE` 再和 `best_*` 比

配对场次不变。每人扫描从 1 拍变成 3 拍（`ST_ISSUE` / `ST_PIPE` / `ST_TAKE`），墙钟大约乘 3，仍远短于旧的 64 拍除法。

`tcl/rtl_ver.tcl` 保持 `rtl-version2`。本树用 `tcl/run_v41_ooc.tcl`。

## 目录（自建，不复用旧 run）

| 路径 | 用途 |
|------|------|
| `rtl-version4.1/` | 本树 RTL |
| `vivado/ooc_v41_S2/` | 阶段2 OOC 报告 / dcp |
| `vivado/ooc_v41_FULL/` | 整片 OOC 报告 / dcp |
| `logs/ooc_v41_*.log` | Vivado 批日志 |
| `tcl/run_v41_ooc.tcl` | 综合 + 布局 + 布线（VU13P-3，100 MHz，OOC） |
| `tcl/open_gui_v41.bat` | 打开 `routed.dcp` |

## 怎么跑

```
sim\run_sim_v41.bat
sim\run_saif_impl_v41_full.bat
tcl\run_v41_ooc.bat S2
tcl\run_v41_ooc.bat FULL
tcl\open_gui_v41.bat
tcl\open_gui_v41.bat FULL
```

自己按步骤点一遍：[`docs/V41_上手过一遍.md`](../docs/V41_上手过一遍.md)

器件：`xcvu13p-fhga2104-3-e`。约束：`constr/ooc_clk_100mhz.xdc`。Vivado 2018.3。

## OOC 读哪些文件

阶段2：`bf_power_est`、`bf_imp_frac_cmp`、`bf_imp_log2`、`bf_imp_scan8`、`bf_imp_top8_pack`、`bf_imp_assign_par`、`bf_s2_kernel`。

不读：`bf_imp_assign.v`、`bf_imp_s2.v`（草稿）、`bf_slnr_div`（不用除法器）。
