# `bf_power_est.v`

$$
P = \lvert acc_re\rvert^2 + \lvert acc_im\rvert^2
$$

取低 `PW=48` bit。源码树：`../rtl-version1/`。

```mermaid
flowchart LR
  V["in_valid  acc"]
  S["拍1: sq_r、sq_i  DSP 平方<br/>bf_power_est.v:15,23-26"]
  A["拍2: power=sq_r+sq_i  out_valid<br/>:27-29"]
  V --> S --> A
```

`v1 <= in_valid; out_valid <= v1` → **有效晚 2 拍**。

## 代码点拨

| 图节点 | 代码 | 说明 |
|---|---|---|
| DSP 平方 | `../rtl-version1/bf_power_est.v:15` | `use_dsp` 的 `sq_r/sq_i`，宽 `2*ACCW` |
| 拍1 | `../rtl-version1/bf_power_est.v:23-26` | `in_valid` 时 `sq <= acc*acc` |
| 和 | `../rtl-version1/bf_power_est.v:17` | 组合 `sum_sq = sq_r + sq_i` |
| 拍2 | `../rtl-version1/bf_power_est.v:28-29` | `v1` 有效时截低 `PW` bit 输出 |
| 有效 | `../rtl-version1/bf_power_est.v:27` | `v1 <= in_valid`，`out_valid <= v1` |

## 伪代码

```text
if in_valid:  sq_r <= acc_re*acc_re;   sq_i <= acc_im*acc_im
v1 <= in_valid
if v1:        power <= (sq_r + sq_i)[PW-1:0]
out_valid <= v1
```

## 检查点

- **1.6** S2 的 `acc_user/acc_code` 必须同样延迟 2 拍（`u2,c2`）。
- 平方和若超过 48 bit 会截断；正常 8×4×128 能量约 36 bit 量级，48 bit 头够，除法器 36 bit 才是窄点（见 `bf_slnr_div`）。
