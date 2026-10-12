# `bf_s6_select.v`

硬件 `assign_codes`：给已定的 K=8 人发互斥码字 + α 屏蔽。无 swap。源码树：`../rtl-version1/`（v2 同文件逻辑）。  
版本3 扫列加宽：[../rtl_flow2&3/14_s2_v3.md](../rtl_flow2&3/14_s2_v3.md)。

```mermaid
flowchart TD
  IN["users_in  8 人  metric 表 m_row  功率 p_mem"]
  SC["按列 0..127 扫<br/>列内 8 路比较树 3 拍<br/>bf_s6_select.v:83-110,147-175"]
  AP["最大格: 该人拿该码  used<br/>:176-181"]
  AL["读该人功率行  α: P·2^16 >= alpha2q·P_sel 则禁码<br/>:122,183-201"]
  LP{"8 人都有码?"}
  IN --> SC --> AP --> AL --> LP
  LP -->|否| SC
  LP -->|是| DONE["users_flat / codes_flat<br/>:215-221"]
```

并列：列增加序；`c_val > bestv` 保小列号；树里 `>=` 保小行号 → NumPy `order='F'`。

## 代码点拨

| 图节点 | 代码 | 说明 |
|---|---|---|
| 状态机 | `../rtl-version1/bf_s6_select.v:45-213` | `S_IDLE/GINIT/SCAN/APPLY/PROD/BLOCK/CHK/DONE` |
| 列扫描 | `../rtl-version1/bf_s6_select.v:147-175` | `scol` 0..127，`sc_ph` 4 相流水 |
| 比较树 | `../rtl-version1/bf_s6_select.v:83-110` | `rowmax2` 函数 + `n1..n3` 三级 |
| 保小行号 | `../rtl-version1/bf_s6_select.v:88` | `a >= b` 时取 `ar`（小行号） |
| 保小列号 | `../rtl-version1/bf_s6_select.v:154-158` | `c_val > bestv` 才替换 |
| 占码 | `../rtl-version1/bf_s6_select.v:176-181` | `codes_r/open_r/used/avail` 更新 |
| α 屏蔽 | `../rtl-version1/bf_s6_select.v:122,183-201` | `lhs_blk = P_sel<<Q`，`lhs>=prod` 则禁码 |
| 重扫 | `../rtl-version1/bf_s6_select.v:164-172,202-204` | `avail` 空时用 `~used` 重扫 |
| 输出 | `../rtl-version1/bf_s6_select.v:215-221` | `users_flat/codes_flat` |

## 伪代码

```text
on start:
    open_r[0..7] = 1;  used = 0;  avail = all 1
    users_r[0..7] = users_in;  codes_r = 0;  t = 0

repeat K times (t = 0..7):
    best_vld = 0;  bestv = 0;  rescan = 0
    loop:
        for scol in 0..127:                       // 列优先 order='F'
            mcol[0..7] = m_row[0..7][scol]
            (c_vld,c_row,c_val) = 8 输入比较树     // >= 保小行号
            if avail[scol] && c_vld:
                if !best_vld || c_val > bestv:     // > 保小列号
                    bestv=c_val; bestrow=c_row; bestcol=scol; best_vld=1
        if best_vld: break
        if !rescan: avail = ~used; rescan=1        // 全禁时放宽重扫
        else:       bestrow = 最小 open 行; break

    // 占码
    codes_r[bestrow] = bestcol;  open_r[bestrow] = 0
    used[bestcol] = 1;           avail[bestcol] = 0

    // α 屏蔽：P[bestrow][c]*2^16 >= alpha2q*P[bestrow][bestcol] 则禁 c
    psel = P[bestrow][bestcol]
    for c in 0..127:
        if psel != 0 && (P[bestrow][c] << 16) >= alpha2q*psel:
            avail[c] = 0

output users_flat, codes_flat
```

## 检查点

- **1.3 GAP**：没有 `swap_pass=1`（v1）。v2 的 swap 在 `bf_s2_kernel` 外层，本文件不变。
- **1.7 / 1.9** 功率地址 `{user,code}`；并列规则。
- `ST_S6` 在本文件不存在（那是 `bf_s2_kernel` 的状态号）。
