# `bf_slnr_div.v`

恢复除法，实现 MATLAB 的

$$
\mathrm{metric}=\left\lfloor \frac{s\cdot 2^{16}}{\max(leak+n,1)}\right\rfloor
$$

源码树：`../rtl-version1/`（图上仍是 v1 `NW=36`）。

```mermaid
flowchart TB
  ST["start: dividend={s, 16'b0}  divisor=leak+n<br/>bf_slnr_div.v:39-43"]
  LP["busy: 每拍 1 bit 商  共 NW+Q 拍<br/>:44-52"]
  SAT["高位非零则 metric 全 1 饱和<br/>:50-51"]
  ST --> LP --> SAT
```

实例数：S2 里 **K×NDIV=256**。

## 代码点拨

| 图节点 | 代码 | 说明 |
|---|---|---|
| 位宽 | `../rtl-version1/bf_slnr_div.v:18-19` | `NW=36`，`DW=NW+Q=52` |
| 分母 | `../rtl-version1/bf_slnr_div.v:26-28` | `den0=leak+n`，为 0 时强制 1 |
| `start` | `../rtl-version1/bf_slnr_div.v:39-43` | `dividend={sig_n,16'b0}`，`divisor=den` |
| 逐位试商 | `../rtl-version1/bf_slnr_div.v:29-31,44-47` | `rem_shift` 比较、减，商左移入 `ge` |
| 饱和 | `../rtl-version1/bf_slnr_div.v:50-51` | 商高于 `MW-1` 位置 1 则全 1 |
| `done` | `../rtl-version1/bf_slnr_div.v:48-49` | 数满 `DW` 拍输出单拍 `done` |

## 伪代码

```text
NW=36; DW=NW+Q                       // Q=16 -> 52 拍
den = leak[35:0] + noise[35:0]
if den == 0: den = 1                 // 对齐 MATLAB max(...,1)

on start:
    dividend = { signal[35:0], 16'b0 }   // 被除数左移 Q 位
    divisor  = den
    rem = 0;  quotient = 0;  bitcnt = 0

each busy cycle:                     // 恢复除法，一拍 1 bit
    rem_shift = { rem[NW-1:0], dividend[DW-1] }
    ge        = (rem_shift >= divisor)
    rem       = ge ? rem_shift - divisor : rem_shift
    quotient  = { quotient[DW-2:0], ge }
    dividend  = { dividend[DW-2:0], 1'b0 }
    if bitcnt == DW-1:
        done   = 1
        metric = (|quotient[DW-2:MW-1]) ? all_1 : quotient[MW-1:0]
```

> v2：`NW = SW = 48`（`../rtl-version2/bf_slnr_div.v`），其余同上。

## 检查点

- **1.1 GAP**：`NW=36`，只取 `signal[35:0]`。MATLAB 全宽。最坏 $\lvert HF\rvert^2$ 与列和可 > $2^{36}$。欲对齐金标：`NW=48`。
- 分母 0 时强制 den=1，与软件 `max(...,1)` 同类。
