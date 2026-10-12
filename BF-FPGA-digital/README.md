# BF-FPGA-digital

> 跨项目协同：[[../跨项目协同_数字FPGA与HE100_RRAM]]。HE-100的量化向量和模拟误差可用于接口验证，但RRAM输出不能作为RTL金标。

数字波束赋形 FPGA 工作区。器件只认 **`xcvu13p-fhga2104-3-e`**。时钟 **100 MHz**。无板卡、无管脚，只做 **OOC**（分阶段 S1/S2/S3 + 整片 `bf_top`）。

## 目录

| 路径 | 用途 |
|------|------|
| `rtl-version1/` | 自检 #1 冻结网表。与已跑完的 `../bf_ooc_100mhz/rtl` **相同**。不要在这里改算法。 |
| `rtl-version2/` | 48 bit 除法、8 人列和、swap。OOC 已跑完，见 [[docs/V2_OOC报告]]。 |
| `tcl/rtl_ver.tcl` | 当前 **`rtl-version2`**。v1 时序报告不要和这棵树混用。 |
| `constr/ooc_clk_100mhz.xdc` | 唯一约束。没有 IOB。 |
| `gold/` | 算法金标 `.py` / `.m`。FPGA 对齐它们，不要改金标去迁就 RTL。 |
| `runs/` | 新跑的报告放这里。v1 整片结果仍在 `../bf_ooc_100mhz/vivado/ooc_FULL/`。 |
| `docs/` | OOC 报告、自检；说明科普 [`大规模MIMO波束赋形FPGA_来龙去脉.md`](docs/大规模MIMO波束赋形FPGA_来龙去脉.md)；微信体 [`大规模MIMO波束赋形FPGA_微信体.md`](docs/大规模MIMO波束赋形FPGA_微信体.md)；续篇资源和时间 [`大规模MIMO波束赋形FPGA_怎么把选择题变便宜.md`](docs/大规模MIMO波束赋形FPGA_怎么把选择题变便宜.md)；综合布线查表 [`OOC辅助知识库.md`](docs/OOC辅助知识库.md)；v4.1 结构图对照 RTL [`V41_算法结构对照_微信体.md`](docs/V41_算法结构对照_微信体.md) / [html](docs/V41_算法结构对照.html)；v4.1 自己点一遍 [`V41_上手过一遍.md`](docs/V41_上手过一遍.md)。 |
| `rtl-version4/` | IMP Top-8/M=3。OOC 写到 `vivado/ooc_v4_S2` 和 `ooc_v4_FULL`，不覆盖 `ooc_*` / `ooc_v3_*`。见 [`rtl-version4/README.md`](rtl-version4/README.md)。 |
| `rtl-version4.1/` | 在 v4 上拆瓷砖 mux / scan8。OOC 写到 `vivado/ooc_v41_S2` 和 `ooc_v41_FULL`，不覆盖 `ooc_v4_*`。见 [`rtl-version4.1/README.md`](rtl-version4.1/README.md)。 |

不再采用：Gowin、VU9P、VCU118 管脚、`pins_vcu118_fullchip.xdc`。

## 版本4 OOC（IMP Top-8 / M=3）

`rtl-version4`。报告目录 **`vivado/ooc_v4_S2`**、**`vivado/ooc_v4_FULL`**（不覆盖金标 `ooc_*` 和 v3）。阶段2 布局 WNS −7.685 ns，布线已停。跑：`tcl\run_v4_ooc.bat S2`。`tcl/rtl_ver.tcl` 仍指向 version2。

## 版本4.1 OOC（拆拍，已布通）

`rtl-version4.1`。报告 **`vivado/ooc_v41_S2`**、**`ooc_v41_FULL`**。指标：[`docs/V41_OOC报告.md`](docs/V41_OOC报告.md)。阶段2 GUI：[`docs/V41_S2_GUI报告.md`](docs/V41_S2_GUI报告.md)。整片 GUI：[`docs/V41_FULL_GUI报告.md`](docs/V41_FULL_GUI报告.md)。自己点：[`docs/V41_上手过一遍.md`](docs/V41_上手过一遍.md)。

## 版本3 整片 OOC（2026-09-15）

`rtl-version3` `bf_top` @ 100 MHz：**WNS +0.260 ns**。指标总表：[[docs/V3_OOC报告]]。报告目录 `vivado/ooc_v3_FULL/`（不覆盖金标 `ooc_*`）。实现后 SAIF：`power_saif.rpt`（匹配 10%，总功耗 6.52 W）。

## 已完成的 v2 整片 OOC（2026-09-11）

`bf_top` @ 100 MHz：**WNS +0.430 ns**。分阶段 + 整片：[[docs/V2_OOC报告]]。报告目录 `vivado/ooc_S1|S2|S3|FULL/`。

## 已完成的 v1 整片 OOC（2026-09-10）

`bf_top` @ 100 MHz：**WNS +0.408 ns**，DSP 4622，LUT ~8.7%。报告：`../bf_ooc_100mhz/vivado/ooc_FULL/`。

## 怎么跑（新树）

`tcl\run_s1s2.bat` 分阶段；`tcl\run_full.bat` 整片。先看 `tcl\rtl_ver.tcl` 指向哪一版 RTL。

亲手 GUI（工程模式，仍是 OOC，无 bitstream）：v2 见 [[docs/GUI亲自跑_版本2]]（`tcl\open_gui.bat`）；v3 打开已布线 dcp 截图见 [[docs/V3_GUI截图报告]]（`tcl\open_gui_v3.bat`）。
