---
date: 2026-09-16
tags:
  - FPGA
  - GUI
  - OOC
  - 版本3
  - 功耗
aliases:
  - v3 GUI 截图报告
---

# 版本3 GUI 截图报告：分阶段功耗 / 能耗从哪来

> [!info] 先回答「要不要单独跑 OOC」
> **算整片里每个阶段的功耗、能耗：不用再跑 S1/S2/S3 分核 OOC。** 打开整片已布线检查点，`Report Power` 的 **By Hierarchy** 里读 `u_s1` / `u_s2` / `u_s3` 的动态瓦数，再乘该段墙钟。
> 分核 OOC 只在你需要 **该核单独的 WNS / 单独布完后的 LUT** 时才跑。v3 的 S1/S3 与 v2 同构，资源时序可继续用 `vivado/ooc_S1`、`ooc_S3`。v3 的 S2 若要独立 WNS，才跑 `tcl\run_v3_ooc.bat S2`，目录必须是 `ooc_v3_S2`，**不要覆盖** `ooc_*`。

对照数字总表：[[V3_OOC报告]]。亲手打开同一份检查点：双击 `tcl\open_gui_v3.bat`（`open_checkpoint` `vivado/ooc_v3_FULL/routed.dcp`）。下面各图数字与 GUI 里 Report Timing / Utilization / Power **同一引擎、同一份 dcp**。不要 Generate Bitstream。

## 0. 器件与 OOC 设定

![器件与顶层](img_v3_gui/00_part.png)

- 器件 **xcvu13p-fhga2104-3-e**，时钟 **10 ns**，综合 **`-mode out_of_context`**
- 顶层 **`bf_top`**（`rtl-version3`）
- 金标 `vivado/ooc_S1|S2|S3|FULL/` 只读

## 1. 时序（GUI：Report Timing Summary）

![Timing Summary](img_v3_gui/01_timing.png)

WNS **+0.260 ns**，TNS 0，WHS **+0.036 ns**，全部 MET。最紧建立路径在 S1 的 `tap_valid` 扇出，不是 S6。

## 2. 资源（GUI：Report Utilization）

![Utilization](img_v3_gui/02_utilization.png)

LUT 32.0 万（18.53%），FF 33.0 万，DSP 4628（37.66%），BRAM tile 122。DSP 几乎全在 S1。

## 3. 整片功耗 vectorless（GUI：Report Power，不读 SAIF）

![vectorless 功耗](img_v3_gui/03_power_vectorless.png)

总 **7.517 W**（动 4.351 / 静 3.167），置信度 Medium。这是默认翻转，**不是**板上电流。相对 v2、写加速比，用这一列。

## 4. 整片功耗 实现后 SAIF（GUI：先 `read_saif` 再 Report Power）

Tcl Console：

```tcl
read_saif -strip_path tb_bf_top/dut C:/Users/123/Desktop/boshufuxing/BF-FPGA-digital/sim/saif_v3/full_impl.saif
report_power
```

![SAIF 功耗](img_v3_gui/04_power_saif.png)

总 **6.523 W**（动 3.379 / 静 3.144）。匹配 **10%（99371/967289）**，未匹配网仍走概率模型，所以总体还是 Medium。DSP 从 1.264 W 收到 **0.532 W**。金标功能仿真已 BFTOP PASS。当作区间下沿，不要写成芯片焦耳。

---

## 5. 每个阶段的功耗、能耗是怎么得来的

![层次功耗与能耗公式](img_v3_gui/05_hierarchy_energy.png)

### 5.1 功耗：读整片层次，不要把三个分核 OOC 的瓦数加起来

Vivado 把动态功耗挂在实例上。整片 `power.rpt` / `power_saif.rpt` 的 **By Hierarchy**：

| 实例 | 是哪个阶段 | vectorless 动态 (W) | 实现 SAIF 动态 (W) |
|---|---|---:|---:|
| `u_s1` | 阶段1 乘加 `bf_s1_kernel` | 2.579 | 1.153 |
| `u_s2` | 阶段2 选择 `bf_s2_kernel` | 1.592 | 2.124 |
| `u_s3` | 阶段3 发射 `bf_s3_kernel` | 0.176 | 0.098 |
| `bf_top` 动态合计 | 三核 + 顶层胶水 | **4.351** | **3.379** |

静态 **约 3.15 W** 是整片漏电，Hierarchy 表里通常不按核切开。所以：

- 系统口径阶段功耗 = **该实例动态瓦数**（上表）
- 分核独立 OOC（v2 `ooc_S1` 总 9.62 W 那种）= 核动态 + **再加一份接近整片的静态**。三个 9.62+4.09+3.93 **禁止相加**。

GUI 操作：Open Implemented Design → Report Power → 左侧或下方 **By Hierarchy**，展开 `bf_top` 下的 `u_s1` `u_s2` `u_s3`。

### 5.2 墙钟：来自仿真拍数，不是来自 OOC

100 MHz → 1 拍 = 10 ns。

| 段 | 拍数从哪来 | 墙钟 |
|---|---|---|
| S1 | `bf_hf_core` acc 流，**2048** 拍（与 v2 相同） | 20.48 µs |
| S2 | `tb_s2_kernel`，刀1+2、NTRIAL=2、S6 流水 **86650** | 0.867 ms |
| 顶层写 Fs | 8 人 × 128 天线 = **1024** 拍 | 10.24 µs |
| S3 8 个符号 | 每符号 8 拍 TDM，**64** 拍 | 0.64 µs |
| **一帧** | S1 与 S2 **同拍 start**，S2 更长，再 Fs，再 S3 | **(86650+1024+64)×10 ns ≈ 0.877 ms** |

### 5.3 能耗：瓦 × 秒，分清「核窗口」和「一帧」

公式就一句：

**能量 (J) = 功耗 (W) × 时间 (s)**

| 你要报的数 | 怎么乘 | 本设计（vectorless） |
|---|---|---|
| 一帧芯片能耗 | `P_total` × 0.877 ms | 7.517 × 0.877 ms ≈ **6.59 mJ** |
| 一帧芯片能耗（SAIF） | 6.523 × 0.877 ms | ≈ **5.72 mJ** |
| S1 核在自己窗口里的动态能 | `P(u_s1)` × 20.48 µs | 2.579 × 20.48 µs ≈ **53 µJ** |
| S2 核动态能 | `P(u_s2)` × 0.867 ms | 1.592 × 0.867 ms ≈ **1.38 mJ** |
| S3 八符号动态能 | `P(u_s3)` × 0.64 µs | ≈ **0.11 µJ** |

S1 的 53 µJ **不能再加到 6.59 mJ 上**：S1 跑的那 20 µs 已经含在 0.877 ms 帧时间里，整片 `P_total` 已经包括 `u_s1`。53 µJ 只说明「乘加核自己在干活时贡献多少动态能」。

### 5.4 要不要单独跑 OOC（对照）

| 目的 | 要不要分核 OOC | 原因 |
|---|---|---|
| 论文/PPT 里 S1、S2、S3 **各多少瓦、多少焦**（系统在一起跑） | **不必** | 整片 Hierarchy 就是同时存在的三块 |
| 整片 LUT/时序/总功耗 | **不必**（已有 `ooc_v3_FULL`） | |
| S1/S3 **单独布线** 的 LUT、WNS | 已有 v2 `ooc_S1` / `ooc_S3`，RTL 同构则 **不必重跑 v3** | |
| v3 S2 **单独** WNS、单独 LUT（不含 S1 扇出） | **要** `run_v3_ooc.bat S2` → `ooc_v3_S2` | 整片 WNS 已被 S1 扇出卡住，不能当成 S2 核的 WNS |
| 把三个分核 `power.rpt` 的 Total On-Chip Power 加总 | **不要** | 静态算了三次 |

---

## 6. 你自己在 GUI 里复现截图

1. 双击 `tcl\open_gui_v3.bat`，等 `routed.dcp` 打开（约 2 min，内存约 10 GB）
2. **Report Timing Summary** → 对图 1
3. **Report Utilization** → 对图 2
4. **Report Power**（不要勾 SAIF）→ 对图 3；切到 By Hierarchy → 对图 5 左列
5. Tcl 里 `read_saif ... full_impl.saif` 再 Report Power → 对图 4
6. 不要 Run Implementation（会再排几小时），不要 Bitstream，不要改 `ooc_*`

v2 工程模式另见 [[GUI亲自跑_版本2]]（`tcl\open_gui.bat` 仍指向 version2）。
