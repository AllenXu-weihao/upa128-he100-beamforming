# HE-100 波束赋形实验结果

这个目录是完整实验结果的统一入口。`weight_actually/` 继续只保存阶段 1
权重写入与写后读回；从 MVM、SLNR 到 Sum-rate 的完整运行统一写入这里。

## 新实验目录

- `03_full_pipeline/<时间>_endpoint_full128/`
- `04_full_resident_adaptive/<时间>_margin.../`
- `05_adaptive_stability/<时间>_adaptive_stability/`
- `06_repeatability/<时间>_trials3_r1/`：校时后的多次独立完整读出实验。

每次完整运行的最终结论位于：

```text
05_final_results/
├── final_comparison.json
├── final_comparison.csv
└── README_最终验收.md
```

## 验收原则

- 主指标：RRAM 选择的 Sum-rate 相对 CPU 金标的性能下降。
- 默认通过阈值：Sum-rate 下降不超过 5%；若 RRAM Sum-rate 更高，下降记为 0。
- 同时保存绝对相对差，用于判断结果是否与 CPU 金标接近。
- `pair_overlap`（例如 6/8、7/8、8/8）仅作为 SLNR 选择差异的诊断指标。
- 即使最终 8 组用户—码字配对没有完全一致，只要 Sum-rate 达到阈值，实验仍可通过。

旧实验仍保留在 `full_pipeline/`、`full_resident_adaptive/`、
`region_calibration/`、`stage2_readout/` 等原目录，不移动、不删除。

## 时间说明

板卡系统时间已于 2026-09-14 16:14:49（Asia/Shanghai）按本机时间校正，
并成功写入 RTC。校正前板卡显示 2026-09-11 09:59，约慢 3 天 6 小时。
因此校正前旧实验目录中的时间是“板卡当时记录的时间”，不能直接当作
准确的实际墙钟时间；原目录名保持不改，以免破坏实验溯源。
