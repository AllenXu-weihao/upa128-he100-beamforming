# RTL 流程图：版本2 与版本3（代码改动）

版本1 整片图仍在 [`../rtl_flow/`](../rtl_flow/README.md)（01–12、`99_full`）。  
本目录只放 **相对 v1 的 S2 改动**（version2 金标）和 **相对 v2 的墙钟改动**（version3）。

下一轮实验前先读：[00_v1v2_做对了什么.md](00_v1v2_做对了什么.md)（BRAM/口数/禁止三维 FF）。  
多次 OOC 之后的判断：[15_踩坑与见解.md](15_踩坑与见解.md)（口数、拍数×周期、NTRIAL 上限）。

用法：Obsidian 打开 `.md`（Mermaid）。源码：`../rtl-version2/`、`../rtl-version3/`。

| 顺序 | Markdown | 源码树 | 改了什么 |
|---|---|---|---|
| 2 | [13_s2_v2.md](13_s2_v2.md) | `rtl-version2` | 除法 48 bit；8 人列和；`swap_pass=1` |
| 3 | [14_s2_v3.md](14_s2_v3.md) | `rtl-version3` | S6 八列；COLSUM 八人/拍；NTRIAL（8 套已放弃） |
| — | [15_踩坑与见解.md](15_踩坑与见解.md) | v2 门禁 + v3 OOC | 坑与判断；不是流程图 |

v1 对照：[S6](../rtl_flow/08_bf_s6_select.md) · [S2 无 swap](../rtl_flow/09_bf_s2_kernel.md)
