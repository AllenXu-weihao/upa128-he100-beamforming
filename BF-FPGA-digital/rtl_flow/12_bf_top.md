# `bf_top.v`

整片总控。S1 与 S2 **同一拍** `start`，否则 S2 会错过 acc 流。源码树：`../rtl-version1/`。

```mermaid
flowchart TD
  W["写 H、F  同时写影子 f_tr/f_ti<br/>bf_top.v:66-73"]
  G["IDLE: mac_start 且 s2_start<br/>:111-113"]
  M["S_MAC 等 mac_done<br/>:114"]
  V["S_WAIT2 等 s2_done<br/>:115-117"]
  C["S_FS: n,k → F[n,codes[k]] 写入 S3 Fs<br/>第 1 拍 fs_pipe=0<br/>:118-126"]
  R["S_READY: x_valid 才进 S3<br/>:127,87"]

  W --> G --> M --> V --> C --> R
```

`f_rdaddr = {fs_addr[9:3], codes_flat[k*7+:7]}` = 天线 n、选中码字。

## 代码点拨

| 图节点 | 代码 | 说明 |
|---|---|---|
| S1 例化 | `../rtl-version1/bf_top.v:48-55` | `bf_s1_kernel` |
| S2 例化 | `../rtl-version1/bf_top.v:57-64` | `bf_s2_kernel`，`alpha2q/noise_q` |
| 影子 F | `../rtl-version1/bf_top.v:66-73` | `f_tr/f_ti[NT*NC]`，与 S1 BRAM 同写口 |
| 拷 Fs | `../rtl-version1/bf_top.v:75-84` | `f_rdaddr={fs_addr[9:3], codes_flat[k]}` |
| S3 例化 | `../rtl-version1/bf_top.v:89-95` | `bf_s3_kernel` |
| 状态机 | `../rtl-version1/bf_top.v:100-131` | `S_IDLE/MAC/WAIT2/FS/READY` |
| 同时 start | `../rtl-version1/bf_top.v:112` | `mac_start=1; s2_start=1` |
| `x_go` | `../rtl-version1/bf_top.v:87` | `x_valid & (st==S_READY)` |

## 伪代码

```text
IDLE:  if start: busy=1; mac_start=1; s2_start=1; -> MAC   // 必须同拍
MAC:   if mac_done: -> WAIT2
WAIT2: if s2_done:  fsc=0; -> FS
FS:    fs_addr  = fsc[9:0]
       code_k   = codes_flat[fs_addr[2:0]]
       f_rdaddr = { fs_addr[9:3], code_k }        // 天线 n, 选中码
       fs_re/im = F_shadow[f_rdaddr]              // BRAM 1 拍
       fs_we    = fs_pipe                          // 打 1 拍写 S3
       if fsc == NT*K: -> READY; done=1; busy=0
       else:           fsc += 1
READY: x_go = x_valid                              // 只有这里才放 x 进 S3
```

## 检查点

- **1.11** $F_s$ 1024 点与 BRAM 1 拍。
- **1.12 / 1.13** OOC 无管脚；器件 VU13P。
- 影子码本与 S1 BRAM 双份存储，写 F 时必须两处都看到 `f_we`（同一端口，OK）。
