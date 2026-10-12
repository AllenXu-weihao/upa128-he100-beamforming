---
date: 2026-09-11
tags:
  - FPGA
  - GUI
  - OOC
  - 版本2
---

# 亲自用 GUI 再跑一遍（版本2）

> [!info] 「正式」指什么
> 批处理已经 OOC 跑通。你要亲手点的是 **Vivado 工程模式**，器件、时钟、无管脚与批处理 **同一套**：`xcvu13p-fhga2104-3-e`、100 MHz、`synth -mode out_of_context`。
> **不是**换 VU9P、不是上 VCU118 管脚、**不要 Generate Bitstream**。

批处理结果（可对照）：[[V2_OOC报告]]

## 0. 先开工程

1. 双击 `BF-FPGA-digital\tcl\open_gui.bat`  
   （没有 `.xpr` 时会先 `create_gui_project.tcl` 建一次）
2. 确认窗口标题/Settings 里器件是 **xcvu13p-fhga2104-3-e**
3. Sources → Design Sources 顶层是 **`bf_top`**（`rtl-version2`）
4. Settings → Synthesis → More Options 里应有 **`-mode out_of_context`**  
   没有就自己填上，否则会去推 IOB，OOC 约束会对不上

仿真顶层：Simulation Sources → **`tb_bf_top`**。

## 1. 只要截图、不重跑（最快）

批处理的布线检查点已经在盘上，打开后数字应与报告一致。

1. Tcl Console：

```tcl
open_checkpoint C:/Users/123/Desktop/boshufuxing/BF-FPGA-digital/vivado/ooc_FULL/routed.dcp
```

2. 建议截的图（Flow Navigator 或 Tcl）：

| 图 | 菜单 / Tcl | 你要对上看什么 |
|---|---|---|
| 器件 | `xcvu13p-fhga2104-3-e`，无 I/O Ports 封装图 | 不是 VU9P |
| 利用率 | Reports → Report Utilization | LUT ~16.2 万，DSP 4622 |
| 时序 | Report Timing Summary | WNS 约 **+0.43 ns**（Setup MET） |
| 功耗 vectorless | Report Power，不要勾 SAIF | 约 6.6 W，Medium |
| 功耗 SAIF | `read_saif -strip_path tb_bf_top/dut sim/saif/full.saif` 再 Report Power | 匹配率约 17%，动态会低于 vectorless |

分阶段检查点：`vivado/ooc_S1|S2|S3/routed.dcp`。

## 2. 亲自点综合 → 布局 → 布线（工程模式 OOC）

整片可能 **1～2 小时**，内存十几 GB。种子不同，WNS 不必和 +0.430 完全一样，过 0 即可。

Flow Navigator，**按顺序**：

1. **Run Synthesis**（等到绿色勾）
2. Open Synthesized Design → Report Utilization（截图）
3. **Run Implementation**（Place + Route）
4. Open Implemented Design
5. **Report Timing Summary** → 截 Setup WNS / TNS 那张表
6. **Report Utilization** → 截 CLB LUT / FF / DSP / BRAM
7. **Report Power** → 环境保持默认 25 °C；先 **不** 读 SAIF，截 vectorless；再按上一节读 SAIF 截一张对照
8. **不要** Run Generate Bitstream

报告另存到 `vivado/gui_v2_full/` 自己建的文件夹，避免覆盖 `ooc_FULL` 批处理结果。

只跑某一个核：Sources 里把顶层改成 `bf_s1_kernel` / `bf_s2_kernel` / `bf_s3_kernel`，再 Run Synthesis（仍要 `-mode out_of_context`）。

## 3. GUI 里跑功能仿真（可选）

1. Simulation Sources 顶层 `tb_bf_top`
2. Run Simulation → Run Behavioral Simulation  
   工作目录要能读到 `sim/vectors/*.mem`（工程根应是 `BF-FPGA-digital`）
3. 跑完 Tcl Console 找 **`BFTOP PASS`**
4. 波形可截 `done`、`users_flat`、`codes_flat`、`y_valid`

单独核：把仿真顶层改成 `tb_s1_kernel` / `tb_s2_kernel` / `tb_s3_kernel`。S2 约 45 万拍。

## 4. 不要点的

> [!warning]
> - Generate Bitstream / I/O Planning 绑封装管脚
> - 换 `xcvu9p` 或加入 `pins_vcu118_fullchip.xdc`
> - 改 `gold/` 里的 `.m` / `.py`

以后若真做上板，另写 **VU13P 板** 的管脚和时钟，与这次 GUI OOC 分开。
