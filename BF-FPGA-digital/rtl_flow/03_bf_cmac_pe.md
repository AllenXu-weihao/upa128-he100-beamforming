# `bf_cmac_pe.v`

一个用户 × 一个码字引擎：每拍 8 根天线的复数乘加。源码树：`../rtl-version1/`。

$$
acc \mathrel{+}= \sum_{t=0}^{7} H_t F_t,\quad
\mathrm{re}=H_rF_r-H_iF_i,\ \mathrm{im}=H_rF_i+H_iF_r
$$

```mermaid
flowchart TB
  H["h_re/h_im  8×8bit"]
  F["f_re/f_im  8×4bit"]
  M["G_MUL: 8 抽头 × 4 实乘 DSP<br/>tap_valid 时写入 prr/pii/pri/pir<br/>bf_cmac_pe.v:29-46"]
  S["组合: re=prr-pii  im=pri+pir<br/>:51-66"]
  T["bf_addtree8 ×2  3 拍<br/>:69-80"]
  A["clear 清零 否则 acc += 树输出<br/>:82-89"]
  H --> M
  F --> M --> S --> T --> A
```

`mul_v <= tap_valid`：乘法寄存 1 拍后再进加法树。

## 代码点拨

| 图节点 | 代码 | 说明 |
|---|---|---|
| 4 实乘 DSP | `../rtl-version1/bf_cmac_pe.v:23-26` | `use_dsp` 标注的 `prr/pii/pri/pir` 四个数组 |
| `G_MUL` | `../rtl-version1/bf_cmac_pe.v:29-46` | 8 抽头循环，位切片 `h_re[t*NB_H +: NB_H]` |
| `mul_v` | `../rtl-version1/bf_cmac_pe.v:47-50` | 乘法结果打 1 拍，再喂加法树 |
| `re/im` | `../rtl-version1/bf_cmac_pe.v:51-66` | 组合减法/加法，8 路各一份 |
| 加法树 ×2 | `../rtl-version1/bf_cmac_pe.v:69-80` | `bf_addtree8 #(.W(NW))`，实虚各一 |
| `acc` 累加 | `../rtl-version1/bf_cmac_pe.v:82-89` | `clear` 优先；`tr_v` 时符号扩展相加 |
| `acc_valid` | `../rtl-version1/bf_cmac_pe.v:81` | 直接取实部树的 `tr_v` |

## 伪代码

```text
// 每个 posedge；t = 0..7 并行，映射到 32 个 DSP
for t in 0..7:
    if tap_valid:
        prr[t] <= hr[t]*fr[t];  pii[t] <= hi[t]*fi[t]
        pri[t] <= hr[t]*fi[t];  pir[t] <= hi[t]*fr[t]
mul_v <= tap_valid                                  // 1 拍

re[t] = prr[t] - pii[t]                             // 组合
im[t] = pri[t] + pir[t]

(tr, tr_v) = addtree8(re, mul_v)                    // 3 拍
(ti, ti_v) = addtree8(im, mul_v)
acc_valid = tr_v

if clear:   acc_re <= 0;            acc_im <= 0
elif tr_v:  acc_re += sext(tr);     acc_im += sext(ti)
```

## 检查点

- 每 PE 32 DSP；128 个 PE → 4096。与 OOC S1 报告一致。
- `clear` 必须在换码字批时拉，否则批次间累加串味。
- 总线切片 `h_re[t*NB_H +: NB_H]` 与 `P=8` 写死的 `re0..re7` 绑定。
