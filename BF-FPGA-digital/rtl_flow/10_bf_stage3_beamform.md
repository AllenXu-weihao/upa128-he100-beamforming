# `bf_stage3_beamform.v`

$$
y[n]=\sum_{k=0}^{7} F_s[n,k]\,x[k]
$$

K=8 拍 TDM：每拍一个 $x[k]$，128 天线同时乘加。源码树：`../rtl-version1/`。

```mermaid
flowchart TB
  FS["Fs 寄存器 128×8×4bit 复数<br/>bf_stage3_beamform.v:31-36"]
  MUX["case kcnt: 取出 Fs[·][k]<br/>:60-74"]
  MUL["128×4 实乘 DSP<br/>:54-57,75-84"]
  ACC["k≠7 累加  k=7 输出 y 清零<br/>:96-121"]
  X["x_valid 流 8 个复数"]
  FS --> MUX --> MUL --> ACC
  X --> MUL
```

## 代码点拨

| 图节点 | 代码 | 说明 |
|---|---|---|
| Fs 写 | `../rtl-version1/bf_stage3_beamform.v:31-36` | `fs_r/fs_i[ant][k]`，`fs_addr[9:3]/[2:0]` |
| `kcnt` | `../rtl-version1/bf_stage3_beamform.v:38-52` | 8 拍循环，`kcnt_f` 供乘用 |
| 8 选 1 | `../rtl-version1/bf_stage3_beamform.v:60-74` | `case(kcnt_f)` 选 `fs_*[ga][k]` |
| 4 实乘 | `../rtl-version1/bf_stage3_beamform.v:54-57,75-84` | `prr/pii/pri/pir`，`use_dsp` |
| 累加/输出 | `../rtl-version1/bf_stage3_beamform.v:96-121` | `last_p` 拍算 y 并清 acc，否则累加 |
| `y_valid` | `../rtl-version1/bf_stage3_beamform.v:103` | `p_vld && last_p` |
| `busy` | `../rtl-version1/bf_stage3_beamform.v:122` | `f_vld \| p_vld` |

## 伪代码

```text
// 写 Fs：Fs[n][k] = F[n, codes[k]]
if fs_we:
    fs_r[fs_addr[9:3]][fs_addr[2:0]] <= wdata_re
    fs_i[fs_addr[9:3]][fs_addr[2:0]] <= wdata_im

// 发射：x_valid 连续 8 拍为一个流
if x_valid:
    xr,xi   <= x
    kcnt_f  <= kcnt
    kcnt    <= (kcnt == 7) ? 0 : kcnt+1
f_vld  <= x_valid
last_f <= x_valid && (kcnt == 7)

for n in 0..127 (并行，512 DSP):
    (fr,fi) = case kcnt_f: fs_r[n][k], fs_i[n][k]
    if f_vld:
        prr[n] <= fr*xr;  pii[n] <= fi*xi
        pri[n] <= fr*xi;  pir[n] <= fi*xr
p_vld  <= f_vld;   last_p <= last_f

if p_vld:
    re = acc_re[n] + prr[n] - pii[n]
    im = acc_im[n] + pri[n] + pir[n]
    if last_p: y_re[n] = re; y_im[n] = im; acc_re/im[n] = 0
    else:      acc_re[n] = re; acc_im[n] = im
y_valid <= p_vld && last_p
```

## 检查点

- **1.10**：不是查找表 ROM。LUT 是 mux/加法；OOC LUT as Memory=0，BRAM=0，DSP=512。
- 每拍需要 128 口读，不能进单口 BRAM。
