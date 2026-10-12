# 数字 FPGA 与 HE-100 RRAM 波束赋形协同约定

## 目的

两个项目使用同一套波束赋形算法语义和对照数据，但保持物理实现、实验记录和性能结论分离：

- [[BF-FPGA-digital/README|BF-FPGA-digital]]：VU13P数字RTL，S1/S2/S3、OOC时序/面积/功耗；
- [[BF-RRAM-python/README|BF-RRAM-python]]：HE-100的RRAM写权重、模拟MVM、读回与误差实验。

## 共同算法接口

共同维度：

```text
B  = 16  候选用户
K  = 8   选择用户
Nt = 128 天线
Nc = 128 DFT候选码字
Nb_h = 8 信道量化
Nb_slnr = 16 / Q16
swap_pass = 1
```

码本位宽必须随实验显式标记：

- 数字FPGA目标：`Nb_w=4`；
- 2026-09-11 HE-100基线：`Nb_w=2`，通过int4物理接口写入；
- 二者不能直接比较数值结果，必须使用相同 `Fr/Fi/Scb` 的配对向量。

共同数据语义：

```text
H: [B,Nt] complex
F: [Nt,Nc] complex DFT codebook
HF: [B,Nc] complex
power: |HF|², full-width integer
users: [K], 0-based internally / 1-based in reports
codes: [K], 0-based internally / 1-based in reports
```

## HE-100成果供数字FPGA借鉴

1. 复数MAC拆分金标：`HrFr-HiFi`、`HrFi+HiFr`。
2. 保存真实量化后的 `Hr/Hi/Fr/Fi/Scb`，可直接成为RTL testbench向量。
3. RRAM幅度存在统一增益偏差；数字FPGA对照应先使用整数原始结果，不能混入模拟增益。
4. 真实硬件会改变用户/码字决策，因此RTL自检必须检查完整选择结果，不能只看局部MAC。
5. 写权重必须写前备份、写后多次读回、逐点验证；可类比FPGA中的BRAM初始化与读回自检。
6. 每次实验固定一个变量，FPGA也应分别记录位宽、并行度、约束和器件型号。

## 数字FPGA成果供HE-100借鉴

1. `|HF|²` 使用完整48 bit；RRAM/CPU分析也不能先截断再选码字。
2. SLNR泄漏只对最终选出的K=8用户求列和，不是全部16人。
3. 必须实现并核对 `swap_pass=1`。
4. 贪心选择的并列规则必须固定，确保Python、MATLAB和RTL可逐项复现。
5. S1/S2/S3分阶段验收方法可映射为RRAM实验的“写权重/MVM/选择”三级验收。
6. RTL的周期数、功耗和能耗口径，提醒HE-100同时记录编程时间、计算时间和板级功耗，不能只报算法输出。

## 共享金标分层

```mermaid
flowchart LR
  A[浮点 MATLAB/Python] -->|量化误差| B[CPU精确整数金标]
  B -->|RTL误差| C[VU13P数字FPGA]
  B -->|模拟/器件误差| D[HE-100 RRAM]
```

- 浮点金标：评价算法上限；
- CPU整数金标：评价相同位宽下的精确MAC和选择；
- VU13P：应与CPU整数金标逐位/逐决策一致；
- HE-100：允许模拟误差，但必须报告误差、决策一致率和通信性能损失。

## 共享实验包建议

每个跨项目对照包至少包含：

```text
manifest.json
Hr.npy / Hi.npy
Fr.npy / Fi.npy
Scb.npy
mac_r_gold.npy / mac_i_gold.npy
power_gold.npy
users_gold.npy / codes_gold.npy
```

`manifest.json`必须记录：维度、各位宽、符号约定、缩放、seed、噪声、alpha、swap_pass、数组顺序和SHA256。

## 禁止混用

1. 不把HE-100的模拟输出当作RTL金标。
2. 不用修改MATLAB/Python金标来迁就RRAM或RTL误差。
3. 不把RRAM的 `it_time` 当成数字FPGA时钟周期。
4. 不把 `set_weight_int4` 等同于 `Nb_w=4`。
5. 不把VU13P OOC功耗与HE-100整板功耗直接比较。
6. 不把 `xcvu13p-fhga2104-3-e` 的既有报告写成真实 `-2-e` 器件结果；器件速度级仍需统一。

## 当前协同优先级

1. HE-100先完成DFT码本写入—读回正确率。
2. 形成固定的128×128、H8/W2共享向量包。
3. 数字FPGA用同一W2向量做一次旁路仿真，验证接口和选择一致性。
4. 再建立H8/W4正式向量包，分别用于VU13P目标和HE-100后续实验。
5. 最后比较准确性、吞吐、功耗和能耗；报告中明确实现边界。
