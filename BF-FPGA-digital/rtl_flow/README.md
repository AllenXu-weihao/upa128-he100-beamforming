# RTL 流程图（先子模块，后整片）

**01–12 与 `99_full` 画的是版本1**（`../rtl-version1/`，与 `bf_ooc_100mhz/rtl` 相同）。

版本2 / 版本3 的**代码改动流程图**在 [`../rtl_flow2&3/`](../rtl_flow2&3/README.md)（不要和本目录的 v1 图混在一起）。

自检表：[`../docs/RTL_SELFCHECK_v1.md`](../docs/RTL_SELFCHECK_v1.md) 与 [`../../bf_ooc_100mhz/RTL_SELFCHECK.md`](../../bf_ooc_100mhz/RTL_SELFCHECK.md)

用法：在 Obsidian 中打开对应 `.md`（Mermaid + `$...$` 数学公式）。每个 `.md` 除流程图外，含 **代码点拨**（图节点 → `文件:行号`）与 **伪代码** 两节。

| 顺序 | Markdown | 源码树 | 角色 |
|---|---|---|---|
| 1 | [01_bf_params.md](01_bf_params.md) | `rtl-version1` | 尺寸 |
| 2 | [02_bf_addtree8.md](02_bf_addtree8.md) | 同上 | 8 输入加法树 |
| 3 | [03_bf_cmac_pe.md](03_bf_cmac_pe.md) | 同上 | 复数 MAC PE |
| 4 | [04_bf_hf_core.md](04_bf_hf_core.md) | 同上 | S1 阵列 |
| 5 | [05_bf_s1_kernel.md](05_bf_s1_kernel.md) | 同上 | S1 壳 |
| 6 | [06_bf_power_est.md](06_bf_power_est.md) | 同上 | \|acc\|² |
| 7 | [07_bf_slnr_div.md](07_bf_slnr_div.md) | 同上 | Q16 除法（图上仍是 v1 `NW=36`） |
| 8 | [08_bf_s6_select.md](08_bf_s6_select.md) | 同上 | assign_codes |
| 9 | [09_bf_s2_kernel.md](09_bf_s2_kernel.md) | 同上 | S2 v1 调度 |
| 10 | [10_bf_stage3_beamform.md](10_bf_stage3_beamform.md) | 同上 | y=Fs x |
| 11 | [11_bf_s3_kernel.md](11_bf_s3_kernel.md) | 同上 | S3 壳 |
| 12 | [12_bf_top.md](12_bf_top.md) | 同上 | 整片总控 |
| 整 | [99_full.md](99_full.md) | v1 | 拼接 + 检查点 |
| v2 | [../rtl_flow2&3/13_s2_v2.md](../rtl_flow2&3/13_s2_v2.md) | `rtl-version2` | S2：48 bit / 8 人列和 / swap |
| v3 | [../rtl_flow2&3/14_s2_v3.md](../rtl_flow2&3/14_s2_v3.md) | `rtl-version3` | S6 多列扫描 |

HTML： [index.html](index.html) · [99_full.html](99_full.html)（未收入 v2/v3） · [S1 的 4096 DSP](s1_dsp_4096.html) · [S1 的 LUT/FF/BRAM](s1_lut_ff_bram.html) · [S2 算法↔硬件](s2_algo_hw.html)
