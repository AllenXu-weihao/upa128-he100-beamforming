# `bf_hf_core.v`

S1 本体。H 用 2D 寄存器；F 按引擎×抽头拆成 1D BRAM。源码树：`../rtl-version1/`。

```mermaid
flowchart TB
  WH["写 H: h_waddr={user,ant}<br/>bf_hf_core.v:41-48"]
  WF["写 F: f_waddr={ant,code}<br/>BRAM 地址 c*(NT/P)+ant/8<br/>:50-88"]
  ST["IDLE → CLEAR 清 PE → FEED 16 组天线<br/>:115-172"]
  WU["FEED 第一拍 tap_valid=0<br/>BRAM 预读；H 用 grp_d，F 用上一拍 grp<br/>:149-165"]
  DR["DRAIN 6 拍排空 PE/树<br/>:174-179"]
  UL["UNLOAD: for user, for cout<br/>acc_code=bat*8+cout<br/>:180-200"]
  NX["下一批码 再 CLEAR 或 done<br/>:186-199"]

  WH --> ST
  WF --> ST --> WU --> DR --> UL --> NX
```

## 代码点拨

| 图节点 | 代码 | 说明 |
|---|---|---|
| 写 H | `../rtl-version1/bf_hf_core.v:39-48` | `h_r/h_i[user][ant]`；`hu=h_waddr[10:7]`，`hn=h_waddr[6:0]` |
| F 地址 | `../rtl-version1/bf_hf_core.v:50-53` | `fn=f_waddr[13:7]`，`fc=f_waddr[6:0]`，`f_tap=fn[2:0]` |
| F BRAM | `../rtl-version1/bf_hf_core.v:67-88` | `CPAR×P` 份 `mem_r/mem_i`，深 `FDEP=NC*NCYC` |
| 读地址 | `../rtl-version1/bf_hf_core.v:56-62` | `f_ridx[g]=(bat*CPAR+g)*(NT/P)+grp` |
| PE 阵列 | `../rtl-version1/bf_hf_core.v:99-113` | 16×8 = 128 个 `bf_cmac_pe` |
| 状态机 | `../rtl-version1/bf_hf_core.v:115-204` | `S_IDLE/CLEAR/FEED/DRAIN/UNLOAD` |
| FEED 总线 | `../rtl-version1/bf_hf_core.v:149-172` | 每拍拼 8 天线，`tap_valid` 从第 2 拍起 |
| DRAIN | `../rtl-version1/bf_hf_core.v:174-179` | `DRAIN=6` 拍排空流水 |
| UNLOAD | `../rtl-version1/bf_hf_core.v:180-200` | 先用户后批内码，`acc_valid` 单拍 |

## 伪代码

```text
IDLE:  if start: bat=0; pe_clear=1; -> CLEAR
CLEAR: grp=0; feed_run=0; -> FEED
FEED:
    if !feed_run:
        feed_run=1; grp = (grp != NCYC-1) ? grp+1 : grp     // 预读一拍
    else:
        tap_valid = 1
        ant = grp_d * 8
        for u in 0..15, t in 0..7:
            hbus[u][t] = H[u][ ant + t ]                    // 用 grp_d 对齐
        for g in 0..7, t in 0..7:
            fbus[g][t] = F_q[g][t]                          // BRAM 已预读
        if grp_d == NCYC-1: -> DRAIN
        elif grp != NCYC-1: grp += 1
DRAIN: 数到 DRAIN(=6) 拍 -> UNLOAD
UNLOAD:
    acc_valid=1; acc_user=uout; acc_code=bat*CPAR+cout
    acc_re/im = PE[uout][cout]
    if cout == CPAR-1:
        if uout == B-1:
            if bat == NBAT-1: busy=0; done=1; -> IDLE
            else:             bat+=1; pe_clear=1; -> CLEAR
        else: uout += 1
    else: cout += 1
```

并行：16 用户 × 8 码引擎 = 128 个 `bf_cmac_pe`。码字 128 分成 16 批（`NBAT=NC/CPAR`）。

## 检查点

- **1.4** 地址打包。
- **1.5** 天线组与 F 一拍对齐（warmup）。
- **1.6 / 1.14** 卸载不是 `u*128+c` 线性序；F 禁止三维 RAM。
