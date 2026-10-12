# 整片拼接

读子文件后再看本图。**本图是版本1**（`../rtl-version1/`）。波形仿真未做。金标仍是 `.m` / `.py`（`swap_pass=1`，全宽 SLNR）。

```mermaid
flowchart TB
  subgraph 主机
    H["H 8bit"]
    F["DFT F 4bit"]
    X["x 8bit 流"]
  end
  subgraph S1
    HF["128 PE × 8 抽头 HF"]
  end
  subgraph S2
    P["|HF|² 48b"]
    U["8 人 rowmax"]
    D["256 除法 Q16"]
    A["s6 assign_codes"]
  end
  subgraph S3
    Y["y = Fs x  TDM-8"]
  end
  H --> HF
  F --> HF
  HF -->|"acc+user+code"| P --> U --> D --> A
  F --> Y
  A -->|"codes"| Y
  X --> Y
```

状态级：

```mermaid
flowchart LR
  T0["top IDLE"]
  T1["S1 FEED/UNLOAD  ‖  S2 FILL"]
  T2["S2 USER/DIV/s6"]
  T3["top 拷 Fs"]
  T4["S3 发射"]
  T0 --> T1 --> T2 --> T3 --> T4
```

## 对照软件

| 软件 | RTL | 关键代码 |
|---|---|---|
| `quantize` H/F | 主机写入（片外） | `../rtl-version1/bf_hf_core.v:39-88` |
| `mvm_hf` / MATLAB MAC | S1 `bf_hf_core` | `../rtl-version1/bf_cmac_pe.v:29-89` |
| `mac**2` | `bf_power_est` | `../rtl-version1/bf_power_est.v:15-29` |
| `argsort max` | S2 `ST_USER` | `../rtl-version1/bf_s2_kernel.v:179-196` |
| `slnr_metric_q` | `bf_slnr_div` | `../rtl-version1/bf_slnr_div.v:33-54` |
| `assign_codes` | `bf_s6_select` | `../rtl-version1/bf_s6_select.v:136-213` |
| `swap_pass=1` | **缺失 1.3** | v2 见 [../rtl_flow2&3/13_s2_v2.md](../rtl_flow2&3/13_s2_v2.md) |
| `F[:,codes] @ x` | S3（Python 选择流程默认没有这一级） | `../rtl-version1/bf_stage3_beamform.v:96-121` |
| 整片调度 | `bf_top` | `../rtl-version1/bf_top.v:100-131` |

## 代码点拨（模块 ↔ 文件）

| 模块 | 文件 | 入口/关键行 |
|---|---|---|
| 尺寸 | `../rtl-version1/bf_params.vh` | `:4-16` |
| 8 路加法树 | `../rtl-version1/bf_addtree8.v` | `:23-32` |
| 复数 MAC PE | `../rtl-version1/bf_cmac_pe.v` | `:29-89` |
| S1 阵列 | `../rtl-version1/bf_hf_core.v` | `:115-204` |
| S1 壳 | `../rtl-version1/bf_s1_kernel.v` | `:23-30` |
| \|acc\|² | `../rtl-version1/bf_power_est.v` | `:15-31` |
| Q16 除法 | `../rtl-version1/bf_slnr_div.v` | `:33-54` |
| 贪心配码 | `../rtl-version1/bf_s6_select.v` | `:136-213` |
| S2 调度 | `../rtl-version1/bf_s2_kernel.v` | `:156-234` |
| 发射波束 | `../rtl-version1/bf_stage3_beamform.v` | `:96-121` |
| S3 壳 | `../rtl-version1/bf_s3_kernel.v` | `:18-24` |
| 整片总控 | `../rtl-version1/bf_top.v` | `:100-131` |

## 伪代码（整片流水）

```text
// 1) 主机写 H、F（影子码本同时写）
write H[u][n]  -> bf_hf_core 2D 寄存器
write F[n][c]  -> bf_hf_core BRAM + bf_top 影子 f_tr/f_ti

// 2) top 同拍放 S1、S2
top: mac_start = 1;  s2_start = 1
  S1: 128 PE × 8 抽头，16 批码字 -> acc(u,c) 流
  S2: FILL |acc|² -> USER 取 8 人 -> LOAD/DIV 256 路 -> s6 贪心配码

// 3) top 用选中的 codes 从影子 F 拷 Fs
for n in 0..127, k in 0..7:
    Fs[n][k] = F[n][ codes_flat[k] ]

// 4) S3 发射
for k in 0..7:                      // TDM
    y[n] += Fs[n][k] * x[k]         // 128 天线并行
```

## 检查点（自检 #1 摘要）

优先修（否则 ≠ MATLAB）：

1. **1.1** 除法 `NW=36` → 应用 48。
2. **1.2** `colsum` 对 16 人累加 → 应先选 8 人再累。
3. **1.3** 无 swap。

已核对 OK：地址打包、S1 F/H 一拍、S1↔S2 标签、s6 并列、`Fs` 拷贝、S3 寄存器而非 LUTRAM。

详表：[`../docs/RTL_SELFCHECK_v1.md`](../docs/RTL_SELFCHECK_v1.md) · [`../../bf_ooc_100mhz/RTL_SELFCHECK.md`](../../bf_ooc_100mhz/RTL_SELFCHECK.md) · 目录 [`README.md`](README.md) · 浏览器 [`index.html`](index.html)
