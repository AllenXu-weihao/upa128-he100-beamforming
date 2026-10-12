# 最终验收结果

- 最终判定：`PASS`
- 主验收指标：Sum-rate
- CPU 金标 Sum-rate：`38.22172951 bit/s/Hz`
- RRAM 选择 Sum-rate：`38.82897331 bit/s/Hz`
- Sum-rate 绝对误差：`0.607243802 bit/s/Hz`
- Sum-rate 有符号相对差：`1.58874%`（正数表示 RRAM 更高）
- 与 CPU 金标的绝对相对差：`1.58874%`
- 相对 CPU 的性能下降：`0%`
- 允许最大性能下降：`5%`
- 是否接近 CPU 金标：`True`
- 是否满足性能保持标准：`True`
- CPU/RRAM 配对重合：`6/8`
- 配对完全一致：`False`

说明：配对重合数只用于定位 SLNR 判决差异。即使 8 组配对不完全一致，
最终通过标准是 RRAM Sum-rate 相对 CPU 金标的下降不超过阈值。若 RRAM
Sum-rate 高于 CPU 金标，性能下降记为 0，同时仍单独报告绝对差，不能把
“性能更高”误判为失败。
