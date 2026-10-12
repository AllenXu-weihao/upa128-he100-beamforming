# version4.1 阶段2 GUI 报告（`bf_s2_kernel`）

只报 **阶段2 核**。dcp：`vivado/ooc_v41_S2/routed.dcp`。  
打开：`tcl\open_gui_v41.bat`（**不要**加 `FULL`）。不要 Bitstream，不要 Run Implementation。

数字与 GUI 同一份检查点。对照总表：[V41_OOC报告](V41_OOC报告.md)。整片另开 `open_gui_v41.bat FULL`。

**截图怎么交：** 按下表文件名存进 `docs/img_v41_s2_gui/`，预览就会自动出现。现在图位是空的。

| 文件 | 截什么 |
|------|--------|
| `00_open_dcp.png` | 刚打开：标题栏、Netlist、Device、Tcl `V41_GUI_DCP_OPEN` |
| `01_timing.png` | Report Timing Summary 总表（WNS/TNS/WHS） |
| `02_path.png` | 最差 Setup 路径（起点/终点/Slack） |
| `03_util.png` | Report Utilization（LUT/FF/DSP/BRAM） |
| `04_power.png` | Report Power 摘要（不要勾 SAIF） |
| `05_hier.png` | Power → By Hierarchy（`u_as` / `u_scan` / `u_top8`） |

---

## 0. 打开检查点

Reports 不用点。窗口应对：标题 `ooc_v41_S2\routed.dcp`，Netlist 顶层 **`bf_s2_kernel`**，器件 `xcvu13p-fhga2104-3-e`。Tcl 有 `V41_GUI_DCP_OPEN`。Device 上核只占一小条，正常。

> 截图 → `img_v41_s2_gui/00_open_dcp.png`
![[Pasted image 20260917175529.png]]
![00 打开 dcp](img_v41_s2_gui/00_open_dcp.png)

---

## 1. 时序总表

**Reports → Timing → Report Timing Summary** → OK。

应对：Setup WNS **+1.269 ns**，TNS 0；Hold WHS **+0.050 ns**；**All user specified timing constraints are met**。时钟 10 ns / 100 MHz。

> 截图 → `img_v41_s2_gui/01_timing.png`
![[Pasted image 20260917175600.png]]![[Pasted image 20260917175743.png]]
![01 Timing Summary](img_v41_s2_gui/01_timing.png)

---

## 2. 最差路径

在 Timing Summary 里点最差那条 Setup，或 **Reports → Timing → Report Timing**（max, 1 path）。

应对：

| | |
|--|--|
| Slack | **1.269 ns**（MET） |
| 起点 | `u_as/u_scan/lin_r_reg[...]` |
| 终点 | `u_as/u_scan/win_n_reg[...]` |
| 数据路径 | 8.719 ns（逻辑 3.85 + 布线 4.87） |
| 级数 | 29 |

这是拆拍后的 `scan8` 内部。若起点是 `u_top8/slot_c`、终点是 `best_col` 的 CE，那是 v4 失败的那条链，不是 v4.1。
![[Pasted image 20260917175745.png]]
![[Pasted image 20260917175839.png]]****> 截图 → `img_v41_s2_gui/02_path.png`

![02 最差路径](img_v41_s2_gui/02_path.png)

---

## 3. 资源

**Reports → Report Utilization** → OK。

| | Used | Util% |
|--|--:|--:|
| LUT | **58641** | 3.39 |
| FF | **10015** | 0.29 |
| DSP | **38** | 0.31 |
| BRAM tile | **0** | 0 |
| F7 / F8 mux | 26808 / 12347 | 瓷砖 mux |

BRAM=0 是因为本核不读 16×128 总账，FF 只有一万，不是成绩单爆炸。DSP 38 是交叉乘，不是阶段1 的 4096。
![[Pasted image 20260917175903.png]]
> 截图 → `img_v41_s2_gui/03_util.png`

![03 Utilization](img_v41_s2_gui/03_util.png)

---

## 4. 功耗（核 OOC，vectorless）

**Reports → Report Power**，**不要勾 SAIF** → OK。

| | W |
|--|--:|
| 总 | **3.392** |
| 动态 | **0.319** |
| 静态 | **3.073** |
| 置信度 | Medium（无 SAIF） |

静态是整片漏电估法，**不要**用 3.392 × 89.93 µs 当阶段2 能耗。核窗口动态能：0.319 × 89.93 µs ≈ **29 µJ**。整片里阶段2 的瓦看 `ooc_v41_FULL` Hierarchy 的 `u_s2`（实现 SAIF **0.048 W**），不要和本核 Total 3.392 加总。
![[Pasted image 20260917175921.png]]
> 截图 → `img_v41_s2_gui/04_power.png`

![04 Power](img_v41_s2_gui/04_power.png)

---

## 5. 层次（可选）

同一份 Power 报告切到 **By Hierarchy**。展开 `u_as`（`bf_imp_assign_par`）、`u_scan`（`bf_imp_scan8`）、`u_top8`（便签本）、`u_p`（`bf_power_est`）。
![[Pasted image 20260917175958.png]]
> 截图 → `img_v41_s2_gui/05_hier.png`

![05 Hierarchy](img_v41_s2_gui/05_hier.png)

---

## 6. 拍数（仿真，不在 GUI）

`sim\run_sim_v41.bat` 或 `sim\run_xsim_v41.bat`：

| | 拍 | @100 MHz |
|--|--:|--:|
| 阶段2 `start`→`done`（含 2048 卸数） | **8993** | 89.93 µs |

人选/码与 v2 金标不同，本核 `PASS` 不查 v2 人和码。

---

## 7. 和 v4 的差别

v4 同核布局 WNS **−7.685 ns**，路径 `slot_c` → 瓷砖 mux → `scan8` → `best_col` CE，一拍 17.6 ns。v4.1 拆成三拍后 WNS **+1.269 ns**。算法仍是 Top-8 / M=3，0 除法器。
