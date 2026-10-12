# `bf_s2_kernel.v`（版本1）

收 S1 的 acc 流，完成挑人、SLNR、配对。源码树：`../rtl-version1/`。版本2 差异见 [../rtl_flow2&3/13_s2_v2.md](../rtl_flow2&3/13_s2_v2.md)。

```mermaid
flowchart TD
  ID["IDLE start"]
  FI["FILL: |acc|² → p_mem[{u,c}]<br/>rowmax  colsum<br/>bf_s2_kernel.v:165-178"]
  US["USER: 按 rowmax 取出 K=8<br/>:179-196"]
  LD["LOAD: 读 8 人 × 32 码<br/>:197-210"]
  DV["DIV: 256 路 bf_slnr_div<br/>:211-214"]
  WR["WR: 写 metric 到 s6<br/>:215-230"]
  W6["S6W: s6_start 等 s6_done<br/>:231"]
  DN["DONE"]

  ID --> FI --> US --> LD --> DV --> WR
  WR -->|还有码批| LD
  WR -->|4 批完| W6 --> DN
```

`ST_S6=6` 已定义但从未 `st<=ST_S6`（**1.15 NOTE**）。除法上一轮 `done` 为单拍，不会在 `ST_DIV` 误触发（**1.16**）。

## 代码点拨

| 图节点 | 代码 | 说明 |
|---|---|---|
| 状态机 | `../rtl-version1/bf_s2_kernel.v:38-232` | `ST_IDLE/FILL/USER/LOAD/DIV/WR/S6W/DONE` |
| 功率对齐 | `../rtl-version1/bf_s2_kernel.v:57-76` | `acc_user/code` 打 2 拍到 `u2,c2` |
| FILL | `../rtl-version1/bf_s2_kernel.v:165-178` | 写 `p_mem{u2,c2}`，累 `colsum[c2]`、`rowmax[u2]` |
| USER | `../rtl-version1/bf_s2_kernel.v:179-196` | 16 人里贪心取 K=8，`taken` 去重 |
| LOAD | `../rtl-version1/bf_s2_kernel.v:197-210` | 一拍读 8 人同列 `prd[kk]`，算 `leak=colsum-sig` |
| DIV | `../rtl-version1/bf_s2_kernel.v:211-214` | `dstart` 后等 `alldone`（256 路） |
| WR | `../rtl-version1/bf_s2_kernel.v:215-230` | 写 `m_row`，4 批后启动 s6 |
| s6 例化 | `../rtl-version1/bf_s2_kernel.v:104-111` | `bf_s6_select` |
| 输出锁存 | `../rtl-version1/bf_s2_kernel.v:238-245` | `s6_done` 时锁 `users_flat/codes_flat` |

## 伪代码

```text
IDLE:  if start: 清 colsum/rowmax/taken; -> FILL

FILL:                                     // 边收 S1 acc 边填表
    if power_valid(u2,c2,pw):
        p_mem[u2][c2] = pw
        colsum[c2]   += pw                // 注意：16 人都加（1.2 GAP）
        rowmax[u2]    = max(rowmax[u2], pw)
        if 收满 B*NC 个: -> USER

USER:                                     // 选用户，不是选码
    repeat K times:
        在 !taken 的 16 人里取 rowmax 最大者 bestr
        users_r[k] = bestr;  taken[bestr] = 1
    batch=0; ld=0; -> LOAD

LOAD:
    prd[0..7] = p_mem[users_r[0..7]][base_c+ld]
    if 1 <= ld <= NDIV:
        dsig[k][ld-1]  = prd[k]
        dleak[k][ld-1] = max(colsum[base_c+ld-1] - prd[k], 0)
    if ld == NDIV: dstart=1; ld=0; -> DIV
    else:          ld += 1

DIV:  if all 256 dividers done: ld=0; -> WR

WR:
    m_row[k][base_c+ld] = dmet[k][ld]
    if ld == NDIV-1:
        if batch == NBAT-1: s6_start=1; -> S6W
        else:               batch+=1;   -> LOAD
    else: ld += 1

S6W:  if s6_done: -> DONE
DONE: busy=0; done=1; -> IDLE
```

## 检查点

- **1.2 GAP**：`colsum` 在 FILL 对 **16 人**累加；软件泄漏只对 **8 人**。v2 改为选出 K=8 后 `ST_COLSUM`。
- **1.6** 标签与 power_est 同 2 拍。
- `dbg_state` 看不到 6 是正常的。
