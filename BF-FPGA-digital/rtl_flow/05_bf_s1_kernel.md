# `bf_s1_kernel.v`

薄封装：端口直连 `bf_hf_core`。OOC 顶层曾用本模块名。源码树：`../rtl-version1/`。

```mermaid
flowchart LR
  IO["h_we / f_we / start"]
  C["bf_hf_core<br/>bf_s1_kernel.v:23-30"]
  O["busy done acc_*"]
  IO --> C --> O
```

## 代码点拨

| 图节点 | 代码 | 说明 |
|---|---|---|
| 端口 | `../rtl-version1/bf_s1_kernel.v:3-22` | 与 `bf_hf_core` 同名同宽 |
| 实例 | `../rtl-version1/bf_s1_kernel.v:23-30` | 一一对应，无中间逻辑 |
| 输出 | `../rtl-version1/bf_s1_kernel.v:15-21` | `busy/done/acc_valid/acc_user/acc_code/acc_re/acc_im` |

## 伪代码

```text
bf_s1_kernel = bf_hf_core        // 纯直连，无额外流水
```

## 检查点

- 无额外流水。查 S1 行为只看 `bf_hf_core`。
