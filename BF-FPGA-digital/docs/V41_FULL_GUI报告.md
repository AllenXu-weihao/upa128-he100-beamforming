# version4.1 整片 GUI 报告（`bf_top`）

只报 **整片**。dcp：`vivado/ooc_v41_FULL/routed.dcp`。  
打开：双击 `tcl\open_gui_v41_FULL.bat`（或 `tcl\open_gui_v41.bat FULL`）。  
**不要**双击 `open_gui_v41.bat`（那是阶段2 核）。不要点 `.tcl`（会当 Altium 打开）。不要 Bitstream，不要 Run Implementation。

数字与 GUI 同一份检查点。对照总表：[V41_OOC报告](V41_OOC报告.md)。阶段2 核另见：[V41_S2_GUI报告](V41_S2_GUI报告.md)。

**截图怎么交：** 按下表文件名存进 `docs/img_v41_full_gui/`，预览就会自动出现。现在图位是空的。

| 文件 | 截什么 |
|------|--------|
| `00_open_dcp.png` | 刚打开：标题栏、Netlist `bf_top`、Device、Tcl `V41_GUI_DCP_OPEN` |
| `01_timing.png` | Report Timing Summary 总表（WNS/TNS/WHS） |
| `02_path.png` | 最差 Setup 路径（`u_s1` `tap_valid`） |
| `03_util.png` | Report Utilization（LUT/FF/DSP/BRAM） |
| `04_power.png` | Report Power 摘要（不要勾 SAIF） |
| `05_hier.png` | Power → By Hierarchy（`u_s1` / `u_s2` / `u_s3`） |
| `06_power_saif.png` | （可选）`read_saif` 后再 Report Power |

---

## 0. 打开检查点

Reports 不用点。窗口应对：

- 标题栏：`ooc_v41_FULL\routed.dcp`
- Netlist 顶层：**`bf_top`**（不是 `bf_s2_kernel`）
- 器件：`xcvu13p-fhga2104-3-e`
- Tcl：`V41_GUI_DCP_OPEN ... ooc_v41_FULL/routed.dcp`

Device 上应铺开一大片（阶段1 DSP 阵列），不是阶段2 那种小岛。

> 截图 → `img_v41_full_gui/00_open_dcp.png`
![[Pasted image 20260917220508.png]]
![00 打开 dcp](img_v41_full_gui/00_open_dcp.png)

---

## 1. 时序总表

**Reports → Timing → Report Timing Summary** → OK。

应对：Setup WNS **+0.485 ns**，TNS 0；Hold WHS **+0.051 ns**；**All user specified timing constraints are met**。时钟 10 ns / 100 MHz。

整片最紧在阶段1，不在阶段2。阶段2 核单独是 +1.269 ns。

> 截图 → `img_v41_full_gui/01_timing.png`
![[Pasted image 20260917220848.png]]
![01 Timing Summary](img_v41_full_gui/01_timing.png)

---

## 2. 最差路径

在 Timing Summary 里点最差那条 Setup。

应对：

| | |
|--|--|
| Slack | **0.485 ns**（MET） |
| 起点 | `u_s1/u_mac/FSM_onehot_state_reg[2]` |
| 终点 | `u_s1/u_mac/tap_valid_reg_rep...` |
| 数据路径 | 约 9.50 ns，几乎全是线 |
| 级数 | **1 级 LUT** |

这是阶段1 `tap_valid` 扇出，和 v3 同一类。若路径在 `u_s2` 的 `scan8`，你开错成阶段2 核了。

> 截图 → `img_v41_full_gui/02_path.png`

![02 最差路径](img_v41_full_gui/02_path.png)

---

## 3. 资源

**Reports → Report Utilization** → OK。

| | Used | Util% |
|--|--:|--:|
| LUT | **143167** | 8.29 |
| FF | **93774** | 2.71 |
| DSP | **4646** | 37.81 |
| BRAM tile | **68** | 2.53 |

DSP 几乎全在阶段1（约 4096）+ 阶段3（512）+ 阶段2（38）。
![[Pasted image 20260917221214.png]]
> 截图 → `img_v41_full_gui/03_util.png`

![03 Utilization](img_v41_full_gui/03_util.png)

---

## 4. 功耗（vectorless，不要 SAIF）

**Reports → Report Power**，**不要勾 SAIF** → OK。

|     |              W |
| --- | -------------: |
| 总   |      **6.210** |
| 动态  |      **3.074** |
| 静态  |      **3.136** |
| 置信度 | Medium（无 SAIF） |

默认翻转，不是板上电流。相对版本、写加速比，用这一列。

> 截图 → `img_v41_full_gui/04_power.png`
![[Pasted image 20260917221019.png]]
![04 Power vectorless](img_v41_full_gui/04_power.png)

---

## 5. 层次：三个阶段的瓦

同一份 Power 报告切到 **By Hierarchy**。展开 `bf_top` 下的 **`u_s1` / `u_s2` / `u_s3`**。

vectorless 动态应对上大约：

| 实例 | 阶段 | 动态 (W) |
|------|------|--:|
| `u_s1` | 阶段1 乘加 | **2.649** |
| `u_s2` | 阶段2 选择 | **0.223** |
| `u_s3` | 阶段3 发射 | **0.197** |

三个核的 Total Power **禁止相加**（静态会算三次）。整片能耗用第 4 节的 6.210 W，或下一节 SAIF 的 4.571 W。

> 截图 → `img_v41_full_gui/05_hier.png`
![[Pasted image 20260917221419.png]]
![05 Hierarchy](img_v41_full_gui/05_hier.png)

---

## 6. （可选）实现后 SAIF

Tcl Console：

```tcl
read_saif -strip_path tb_bf_top/dut C:/Users/123/Desktop/boshufuxing/BF-FPGA-digital/sim/saif_v41/full_impl.saif
report_power
```

再截 Power 摘要。应对：总 **4.571 W**（动 1.472 / 静 3.099），匹配 **46%（204010/445514）**，置信度 **High**。Hierarchy 动态：`u_s1` **1.302** / `u_s2` **0.048** / `u_s3` **0.115**。

没有这份 saif 就跳过，用已跑好的 `vivado/ooc_v41_FULL/power_saif.rpt`。

> 截图 → `img_v41_full_gui/06_power_saif.png`
![[Pasted image 20260917221719.png]]
![[Pasted image 20260917221753.png]]
---

## 7. 拍数 / 能耗（仿真，不在 GUI）

| 段 | 拍 | @100 MHz | 动态能（SAIF 瓦 × 活跃时间） |
|--|--:|--:|--:|
| 阶段1（MAC+卸数） | 2304 | 23.04 µs | 1.302 × 23.04 µs ≈ **30 µJ** |
| 阶段2（含 2048 卸数） | 8993 | 89.93 µs | 0.048 × 89.93 µs ≈ **4 µJ** |
| 装 Fs | 1024 | 10.24 µs | — |
| 阶段3（8 符号 = 8 次 MVM） | 64 | 0.64 µs | ≈ **0.07 µJ** |
| 整片 `start`→`done` | 10420 | 104.20 µs | — |
| **一帧** | ≈10484 | **≈105 µs** | 4.571 × 105 µs ≈ **0.48 mJ** |
![[Pasted image 20260918120052.png]]
黄线停在 289.625 µs，busy/start 都已回到 0，users_flat 锁在 f0321497（7 9 4 1 2 3 0 15）。
阶段1 与阶段2 同拍 `start`，帧时间不是三段相加。人选 `7 9 4 1 2 3 0 15`，码 `4 6 106 38 23 66 45 86`。
