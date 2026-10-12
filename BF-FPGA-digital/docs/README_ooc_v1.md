# 100 MHz OOC 波束赋形核 / 100 MHz OOC beamforming kernels

高性能器件上的**分阶段算法核**（先 OOC，后整片管脚）。时钟 100 MHz（10 ns）。  
Staged **algorithm kernels** on a high-end part (OOC first, package pins later). Clock **100 MHz** (10 ns).

| | 中文 | English |
|---|---|---|
| 工程根目录 | `C:\Users\123\Desktop\boshufuxing\bf_ooc_100mhz\` | same |
| Vivado | 2018.3：`E:\Vivado_2018.3\Vivado\2018.3\bin\vivado.bat` | Vivado 2018.3 |
| **OOC / 算法核唯一器件** | **`xcvu13p-fhga2104-3-e`（VU13P，-3）**。S1/S2/S3 都是这颗。 | **Only this part** for all OOC kernels |
| OOC 约束 | 只用 `constr/ooc_clk_100mhz.xdc`（虚拟 `clk`，无封装管脚、无 IOB） | clock XDC only; no package pins |
| `pins_vcu118_fullchip.xdc` | **未参与 OOC**。注释里的 VCU118 / `xcvu9p-flga2104-2-e` 是另一块开发板草稿，**不是**当前综合目标 | unused VCU118/VU9P pin draft; **not** the OOC part |

OOC = 核在 FPGA 布线资源上的时序/面积/功耗，不接板子。整片 bitstream 必须仍用 **同一颗 VU13P**，再按**实际 VU13P 板**写管脚 + MMCM；不能拿 VCU118 的 VU9P 管脚去烧 VU13P。  
OOC = fabric timing/area/power with no board. A full bitstream must stay on **VU13P** and use that board’s pinout — do not reuse VCU118/VU9P pins.

---

## 金标 / Golden reference

**算法金标是软件，不是本目录 RTL。不要改 `.m` / `.py` 去迁就 FPGA。**  
**The algorithm gold is software, not this RTL. Do not retune `.m` / `.py` to match the FPGA.**

| 文件 | 作用 |
|---|---|
| `..\BF_FPGA.m` | 数字 MAC 模型：`SwapPass=1`，`Nb_w=2` + `bit_1_cb` |
| `..\BF_Memristor.py` / `..\BF_Memristor_shuzi.py` | 量化 + HF + SLNR：`swap_pass=1`，DFT 码本 `Nb_w=4`；`shuzi` 把阵列 MVM 换成 HE-100 |

FPGA 与忆阻器 MVM 的**最终用户/码字/功率**应对齐上述默认。当前 S2 RTL **还没有 swap**，`sim/tb2_expected.vh` 是 **`swap_pass=0` 的 DUT 自洽向量**（归档 H/F、48-bit $\lvert HF\rvert^2$），**不是**金标。  
FPGA and memristor MVM **final** users/codes/power must match those defaults. Current S2 has **no swap**; `sim/tb2_expected.vh` is a **DUT self-check** with `swap_pass=0` (archive H/F, 48-bit $\lvert HF\rvert^2$), **not** the gold.

`noise_q=2848`、`alpha2q=41943` 来自量化噪声换算，与是否 swap 无关。  
Those two constants come from quantization/noise scaling and do not depend on swap.

---

## 目录 / Layout

```
bf_ooc_100mhz/
  rtl/     参数与三级核
  constr/  100 MHz OOC 时钟；整片管脚草稿
  tcl/     批跑 OOC / GUI 工程
  sim/     S2 行为仿真与期望
  sw/      向量核对脚本
  vivado/  ooc_S1|S2|S3 报告与 DCP
  logs/    实验表与 Vivado 日志
```

| 阶段 | Top | RTL | 功能 |
|---|---|---|---|
| S1 | `bf_s1_kernel` | `bf_hf_core.v` `bf_cmac_pe.v` `bf_addtree8.v` | $H\times F$ 复数 MAC。H：2D 寄存器；F：每引擎/抽头 1D BRAM（避免 2018.3 三维 RAM 推成海量 FF） |
| S2 | `bf_s2_kernel` | `bf_power_est.v` `bf_slnr_div.v` `bf_s6_select.v` | $\lvert acc\rvert^2$（48 bit）、Q16 SLNR、α 屏蔽、贪心配对（尚无 swap） |
| S3 | `bf_s3_kernel` | `bf_stage3_beamform.v` | $y=F_s x$，TDM-8，每拍 512 实乘 |

参数见 `rtl/bf_params.vh`：16 用户 × 128 天线 × 128 码字；H 8 bit，F 4 bit；`P=8` 抽头，`CPAR=8` 码字引擎；`NDIV=32`，K=8 同一波 → **256** 路恢复除法，度量 **4** 批（归档 v2：`NDIV=16`、每次 1 用户 → 64 批）。  
Params in `rtl/bf_params.vh`: 16 users × 128 ants × 128 codes; H 8-bit, F 4-bit; `P=8` taps, `CPAR=8` code engines; `NDIV=32` with K=8 in one wave → **256** restoring dividers, **4** metric batches (archive v2: `NDIV=16`, one user → 64 batches).

估计周期（能耗）：S1 2432，S2 7800，S3 8。$E_{\mu\mathrm{J}} = P_{\mathrm{W}}\times N_{\mathrm{cycles}}/100$（100 MHz）。  
Cycle estimates (energy): S1 2432, S2 7800, S3 8. $E_{\mu\mathrm{J}} = P_{\mathrm{W}}\times N_{\mathrm{cycles}}/100$ at 100 MHz.

---

## 数据流 / Datapath

```
写 H、F  →  S1: HF MAC  →  acc_re/im + valid
                         →  S2: |HF|² → SLNR 除法 → 贪心选用户/码字
选中的 Fs、x  →  S3: y = Fs · x
```

S1：H 按 8 天线抽头分组；F 按码字引擎复制 BRAM；8 用户并行码字 × 8 抽头 × 4 实乘（DSP）。  
S2：功率 48 bit，与 Python 整数 $\lvert HF\rvert^2$ 对齐（归档低 32 bit 会改码字）。  
S3：VU13P 可全并行，TDM-8 对「选码字」时延帮助不大。

S1: H grouped in 8-antenna taps; F replicated in BRAM per code engine; 8 parallel codes × 8 taps × 4 real muls (DSP).  
S2: 48-bit power matches Python integer $\lvert HF\rvert^2$ (archive 32-bit trunc changes codes).  
S3: full parallel is possible on VU13P; TDM-8 does not help code-selection latency much.

---

## 1. 功能仿真 / Functional sim（先于 GUI 截图）

向量在 `sim/vectors/` 之后，在本目录：

```
xvlog -i rtl -i sim sim/tb_s2_kernel.v rtl/*.v
xelab tb_s2_kernel -snapshot s2snap
xsim s2snap -run all
```

或 `sim\run_xsim.bat`。GUI：Simulation → Run Behavioral Simulation。观察 `dut/busy` `done` `dbg_state`、`users_flat` `codes_flat`、`acc_valid`。

`tb2_expected.vh` 为 1-based DUT 期望（`swap_pass=0`）。归档 v2 码字因 32-bit 截断而不同。Tcl 控制台 `PASS`；周期数用于能耗。  
`tb2_expected.vh` is 1-based DUT expect (`swap_pass=0`). Archive v2 codes differ due to 32-bit trunc. Console `PASS`; cycle count feeds energy.

Icarus（可选）：

```
iverilog -g2012 -I rtl -I sim -o sim/s2.vvp sim/tb_s2_kernel.v rtl/bf_params.vh rtl/bf_power_est.v rtl/bf_slnr_div.v rtl/bf_s6_select.v rtl/bf_s2_kernel.v
vvp sim/s2.vvp
```

VCD：`sim/s2_kernel.vcd`。

---

## 2. 分阶段 OOC / Staged OOC

三阶段自动记录（S3 → S2 → S1）：

```
tcl\run_all.bat
```

S3 已通过后只重跑 S2+S1（F 的 BRAM、S2 位宽修复）：

```
tcl\run_s1s2.bat
```

仅 S2：`vivado -mode batch -source tcl/run_ooc_s2.tcl`

日志：

- `logs/exp_YYYYMMDD_HHMMSS.md` 本次表
- `logs/experiment_log.csv` 累计
- `vivado/ooc_S1|S2|S3|ooc_FULL/` timing / util / power / routed DCP
- `logs/vivado_all.log` 或 `logs/vivado_s1s2.log` 或 `logs/vivado_full.log`

已测（vectorless，100 MHz OOC）：

| Stage | Status | WNS (ns) | LUT | DSP | BRAM | Power (W) | note |
|---|---|---:|---:|---:|---:|---:|---|
| S3 | PASS | +1.133 | 15759 | 512 | — | 3.934 | 约 8 min |
| S2 | PASS | +2.849 | 65283 | 14 | 27 | 4.002 | 约 689 s |
| S1 | PASS | +0.231 | 68624 | 4096 | 64 | 9.703 | 约 3585 s；F 已上 BRAM |

GUI 回放：器件 VU13P-3；加 `rtl/`（include `rtl/`）；**只**加 `ooc_clk_100mhz.xdc`；Settings → **Out of Context**；综合+实现；截 Timing / Utilization / Power。不要加管脚 XDC。  
GUI replay: part VU13P-3; add `rtl/` (include dir `rtl/`); **only** the OOC clock XDC; Out of Context; synth+impl; screenshot timing/util/power. Do not add the pin XDC.

可选 SAIF：仿真后对 routed DCP `read_saif`，再 `report_power`。  
Optional SAIF on the routed DCP after sim.

---

## 3. 整片 S1+S2+S3 / Full chip

顶层 `rtl/bf_top.v`：S1 与 S2 同时启动（acc 流带 `acc_user/acc_code`），选完后从码本拷 `F_s`，再收 `x` 做 S3。仍是 **OOC 100 MHz、无板级管脚**（`y` 有 4096 bit，不能拉到 IOB）。

```
tcl\run_full.bat
```

报告：`vivado/ooc_FULL/`，日志 `logs/vivado_full.log`。预计 DSP ≈ 4096+512，时间可能超过 S1 的 1 小时。

尚无 VU13P 封装管脚；`pins_vcu118_fullchip.xdc` 不要加进本跑。

---