# IM-BF RRAM 图索引与使用说明

数据来源：

`板上代码/20260915_2205_UPA128_HE100_915_1完整复现/01_UPA128_部署与结果/UPA128_HE100_results/20260915_213332_003759_20260915_1_UPA128_he100`

生成脚本：`scripts/generate_im_bf_figs.mjs`

每张图同时保存白底 300 dpi PNG 和同名 SVG 矢量源图。SVG 中的文字、线条、坐标、标记和箭头保持矢量；矩阵热图作为原始离散数据的无损 PNG 层嵌入 SVG。主图宽度为 2400 px，适合先按双栏图排版。

逐图学术解读：`RRAM_IM_BF_逐图学术解读_20260916.pdf`。该 PDF 共 19 页，逐图说明数据来源、读图方法、Insight、可用于论文的结论、证据边界和建议位置。

PDF 生成脚本：`scripts/build_rram_figure_report.py`。

## 图文件

1. `00_gallery.png`：全部图片的缩略图总览。
2. `01_scenario_and_two_stage_rram_chain.png`：16 用户、16×8 UPA、两阶段 RRAM 波束赋形和板上证据链。无线场景为依据 MATLAB 固定用户坐标绘制的示意图。
3. `02_rram_physical_mapping_and_differential_cell.png`：端点差分三值编码、chip_id=1 的八块实际地址及实验控制参数。物理布局为非等比例示意图，不是芯片显微照片。
4. `03_codebook_and_selected_beams.png`：128×128 复数三值码本，以及一个选中码字在 16×8 阵面上的实部、虚部分布。
5. `04_query_weight_write_readback.png`：Fr0、Fi0、Fr1、Fi1 的设定权重、连续读回权重和误差热图。
6. `05_precoder_weight_write_readback.png`：Wr0、Wi0、Wr1、Wi1 的设定权重、连续读回权重和误差热图。
7. `06_weight_programming_metrics.png`：八区域连续权重 NRMSE、物理 cell 精确失配和逻辑三值失效率。用于区分“分类正确”和“模拟幅值准确”。
8. `07_query_mvm_fidelity.png`：第一阶段 H·F 的 CPU–RRAM 散点、响应热图、误差热图和误差分布。
9. `08_region_calibration_validation.png`：八个物理区域在独立验证数据上的校准结果。
10. `09_user_codeword_selection.png`：CPU/RRAM 响应功率图、8 组用户—码字配对和选择阶段 Sum-rate 损失。
11. `10_precoder_fidelity.png`：第二阶段目标预编码矩阵、Hadamard 导频识别出的实测有效预编码矩阵及矩阵误差。
12. `11_radiation_pattern_target_vs_rram.png`：由目标和实测有效预编码矩阵计算的 16×8 UPA 远场方向图。它是板上矩阵测量结果的无线物理推导，不是暗室直接辐射测量。
13. `12_input_readout_operating_point.png`：输入幅度、SDK 返回累计原始量、预编码 NRMSE 和 Sum-rate。SDK 原始量不是单次 4-bit ADC 码；当前数据不能直接证明 ADC 从未撞轨。
14. `13_effective_channel_and_stream_rates.png`：数字参考、RRAM 配对加 CPU 理想预编码、完整 RRAM 三种有效信道和逐流速率。
15. `14_sum_rate_end_to_end.png`：输入幅度扫描、三次重复读出的误差条、最佳点和损失分解。
16. `15_experiment_provenance.png`：时间、脚本哈希、MATLAB 哈希、物理地址、编程和读出条件及当前证据边界。

## 论文编排建议

- 主文优先使用 01、02、07、09、11、14。
- 03、04、05、06、08、10、12、13、15 放 Extended Data 或 Supplementary Information。
- `14_sum_rate_end_to_end.png` 的误差条只表示相同已编程权重下的三次预编码/读出重复性，不能代替多次重新写权重的器件编程统计。
- `11_radiation_pattern_target_vs_rram.png` 适合说明模拟误差的无线物理后果；若论文声称实测辐射方向图，还必须补暗室或 OTA 测量。
- 为增强“真实板卡实验”证据，建议后续补充 HE-100 板卡实拍、供电/功耗测量照片、示波器或逻辑分析仪时序，以及单次 ADC rail-hit 计数。

## 当前数据支持的核心结论

- 八个权重区域连续权重 NRMSE 为约 1.41%–2.10%。
- 第一阶段 H·F 的复数相关性为 0.98786，复数 NRMSE 为 0.15545。
- RRAM 与 CPU 用户—码字配对重合 7/8。
- MATLAB/CPU 数字参考为 32.953 bit/s/Hz。
- RRAM 配对加 CPU 理想后续计算为 32.209 bit/s/Hz。
- 完整实测 RRAM 在输入幅度 32 时平均为 31.455 bit/s/Hz，相对数字参考下降约 4.55%。
