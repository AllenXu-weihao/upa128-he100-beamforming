# `bf_params.vh`

只提供 `` `define ``，没有时序。所有 `.v` 第一行 `` `include "bf_params.vh" ``。源码树：`../rtl-version1/`。

```mermaid
flowchart TB
  P["B=16 用户 · NT=128 天线 · NC=128 码 · K=8 流<br/>bf_params.vh:4-7"]
  Q["NB_H=8 · NB_W=4 · ACCW=32 · PW=48 · Q=16<br/>:8-15"]
  S1["P=8 抽头/PE · CPAR=8 码字引擎<br/>:10-11"]
  S2["NDIV=32 → 度量 4 批 · 256 路除法<br/>:16"]
  P --> Q --> S1 --> S2
```

## 代码点拨

| 宏 | 代码 | 含义 | 谁在用 |
|---|---|---|---|
| `BF_B` | `../rtl-version1/bf_params.vh:4` | 16 用户 | `bf_hf_core`、`bf_s2_kernel` |
| `BF_NT` | `../rtl-version1/bf_params.vh:5` | 128 天线 | `bf_hf_core`、`bf_stage3_beamform` |
| `BF_NC` | `../rtl-version1/bf_params.vh:6` | 128 码字 | `bf_hf_core`、`bf_s6_select` |
| `BF_K` | `../rtl-version1/bf_params.vh:7` | 8 流 | `bf_s6_select`、`bf_stage3_beamform` |
| `BF_NB_H` | `../rtl-version1/bf_params.vh:8` | H 8 bit | `bf_cmac_pe` 的 `NB_H` |
| `BF_NB_W` | `../rtl-version1/bf_params.vh:9` | F 4 bit | `bf_cmac_pe` 的 `NB_W` |
| `BF_P` | `../rtl-version1/bf_params.vh:10` | 8 抽头/PE（写死） | `bf_addtree8` / `bf_cmac_pe` 的 8 路 |
| `BF_CPAR` | `../rtl-version1/bf_params.vh:11` | 8 码字引擎 | `bf_hf_core` 的 `CPAR` |
| `BF_ACCW` | `../rtl-version1/bf_params.vh:12` | 累加 32 bit | `bf_cmac_pe` 的 `ACCW` |
| `BF_PW` | `../rtl-version1/bf_params.vh:13` | 功率 48 bit | `bf_power_est` 的 `PW` |
| `BF_MW` | `../rtl-version1/bf_params.vh:14` | 度量 24 bit | `bf_slnr_div` 的 `MW` |
| `BF_Q` | `../rtl-version1/bf_params.vh:15` | Q16 定点 | `bf_slnr_div` 的 `Q` |
| `BF_NDIV` | `../rtl-version1/bf_params.vh:16` | 32 路/批 | `bf_s2_kernel` 的 `NDIV` |

> v2 另加 `BF_SWAP_PASS=1`（`../rtl-version2/bf_params.vh:17`），v1 没有。

## 伪代码

```text
B=16; NT=128; NC=128; K=8
NB_H=8; NB_W=4; P=8; CPAR=8
ACCW=32; PW=48; MW=24; Q=16; NDIV=32

// 派生常量（各模块内 localparam）
NCYC = NT / P   = 16          // bf_hf_core.v:34
NBAT = NC / CPAR = 16         // bf_hf_core.v:35
DW   = NW + Q   = 36 + 16 = 52  // bf_slnr_div.v:19
DSP_S1 = B * CPAR * P * 4 = 4096
DSP_S3 = NT * 4 = 512
```

DSP 粗算：S1 = B×CPAR×P×4 = 4096；S3 = NT×4 = 512。

## 检查点

- 改尺寸必须整片一起改；`bf_cmac_pe` / `bf_addtree8` 把 8 路写死，**P 必须保持 8**。
- 与金标软件默认同为 16×128×128；缩规模后不能对 `.m`。
