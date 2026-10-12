# `bf_s3_kernel.v`

薄封装：直连 `bf_stage3_beamform`。`y_re/y_im` 各 `NT*16=2048` bit。源码树：`../rtl-version1/`。

```mermaid
flowchart LR
  I["fs_we / x_valid"]
  C["bf_stage3_beamform<br/>bf_s3_kernel.v:18-24"]
  O["y  y_valid  busy"]
  I --> C --> O
```

## 代码点拨

| 图节点 | 代码 | 说明 |
|---|---|---|
| 端口 | `../rtl-version1/bf_s3_kernel.v:3-17` | 与 `bf_stage3_beamform` 同名同宽 |
| 实例 | `../rtl-version1/bf_s3_kernel.v:18-24` | 一一对应，无中间逻辑 |
| y 位宽 | `../rtl-version1/bf_s3_kernel.v:13-14` | `NT*16 = 2048` bit × 实/虚 |

## 伪代码

```text
bf_s3_kernel = bf_stage3_beamform   // 纯直连
```

## 检查点

- **1.13**：整片不能把 y 接到封装管脚。
