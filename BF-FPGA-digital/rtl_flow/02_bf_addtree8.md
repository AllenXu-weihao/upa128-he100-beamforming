# `bf_addtree8.v`

把 8 个有符号数加成一个数，流水 3 拍。给 `bf_cmac_pe` 的实部/虚部各实例化一次。源码树：`../rtl-version1/`。

```mermaid
flowchart LR
  I["d0..d7  vin"]
  A["拍1: 4 个两两加<br/>bf_addtree8.v:23-26"]
  B["拍2: 2 个两两加<br/>:28-29"]
  C["拍3: 1 个加 → sum  vout<br/>:31-32"]
  I --> A --> B --> C
```

`W` 为输入位宽，`sum` 为 `W+3` bit（三次加的保护位）。

## 代码点拨

| 图节点 | 代码 | 说明 |
|---|---|---|
| `d0..d7` / `vin` | `../rtl-version1/bf_addtree8.v:9-11` | 8 个 `W` bit 有符号输入 |
| 拍1 四对 | `../rtl-version1/bf_addtree8.v:23-26` | `s1_k <= d(2k)+d(2k+1)`，中间宽 `W+1` |
| 拍2 两对 | `../rtl-version1/bf_addtree8.v:28-29` | `s2_0<=s1_0+s1_1`，`s2_1<=s1_2+s1_3`，宽 `W+2` |
| 拍3 `sum` | `../rtl-version1/bf_addtree8.v:31` | `sum<=s2_0+s2_1`，宽 `W+3` |
| `v1/v2/vout` | `../rtl-version1/bf_addtree8.v:27,30,32` | `vin` 逐拍右移，`vout` 与 `sum` 同拍 |

## 伪代码

```text
// 全流水，无反馈；每个 posedge 同时更新三级
stage1: for k in 0..3: s1[k] <= d[2k] + d[2k+1];   v1   <= vin
stage2: s2[0] <= s1[0] + s1[1];  s2[1] <= s1[2] + s1[3];  v2 <= v1
stage3: sum   <= s2[0] + s2[1];   vout <= v2

// 位宽: d = W, s1 = W+1, s2 = W+2, sum = W+3
// 延迟: vout 相对 vin 固定 3 拍
```

## 检查点

- `vout` 相对 `vin` 固定 3 拍；上游 `mul_v` 必须已经对齐乘法结果。
- 没有 DSP，是普通加法器。
