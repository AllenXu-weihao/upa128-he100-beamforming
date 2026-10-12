# HE-100 波束赋形板上代码人工核查

核查日期：2026-09-14  
核查对象：当天从 HE-100 `/root/He-100_Demo/Simple_MVM/boshushuxing` 与 `/root/He-100_Demo/He100_sdk` 拷回的代码快照。  
目标：只核查 RRAM 模拟存内计算链路，厘清权重写入、输入激励、列电流/ADC 读出和误差处理的机理；CPU 上的 SLNR、Sum-rate 只作为下游消费者，不混入模拟计算误差定义。

## 1. 快照完整性

- `beamforming_working/`：板上 `boshushuxing` 顶层 Python 文件，共 37 个。
- `He100_sdk/`：板上 SDK Python 源码，共 4 个。
- 共 41 个文件，已用 SHA-256 对板上文件和本地文件逐一核对，内容一致。
- 本文所有结论均基于该快照；未把旧实验输出、CSV 和图片当成代码事实。

## 2. 一句话结论

波束赋形算法要存的是复数码本 `F` 的实部 `Fr` 和虚部 `Fi`。当前较可靠的做法不是把算法三值 `-1/0/+1` 直接写成相邻状态 `7/8/9`，而是用相邻两列的端点状态 `0/15` 保存符号，再以两列读出之差恢复等效三值权重：

$$
q \in \{-1,0,+1\}
\quad \longrightarrow \quad
\left(c_{+},c_{-}\right)
\quad \longrightarrow \quad
q_{\mathrm{eff}} = \frac{c_{+}-c_{-}}{15}
$$

这里的 `q` 是算法系数；`0/15` 是 SDK/芯片的目标状态码；RRAM 真正保存的是可产生不同读电流的电导状态。它们不是同一种物理量。

## 3. 完整数据流与 CPU / FPGA / RRAM 边界

```mermaid
flowchart TD
    A[CPU: 生成复数 DFT 码本 F] --> B[CPU: nb_w=2 量化]
    B --> C[Fr / Fi 三值矩阵 -1,0,+1]
    C --> D[CPU: 相邻双列端点编码]
    D --> E[SDK: signed -8/+7 加 8]
    E --> F[目标状态码 0/15]
    F --> G[FPGA/驱动: BlockProgram 时序]
    G --> H[RRAM: 电导状态 G+ / G-]

    I[CPU: Hr / Hi int8 输入] --> J[SDK calculate: data_type=7 expand_mode=1]
    J --> K[FPGA/驱动: 位展开、读脉冲、ADC采样及累加]
    K --> H
    H --> L[模拟域: 各行 V×G 的列电流求和]
    L --> M[ADC及数字累加: int32输出码]
    M --> N[CPU: 相邻列差分]
    N --> O[CPU: +x/-x 反极性差分]
    O --> P[CPU: 分段累加与多次平均]
    P --> Q[四个实数MVM重组复数 HF]
    Q --> R[CPU: 功率、SLNR交换、Sum-rate]
```

当前板上 Python 实验的边界是：

- CPU：生成 `H/F`、量化、端点编码、调用 SDK、结果差分、校准、复数重组、SLNR 与 Sum-rate。
- FPGA 与底层 C 库：把 int8 输入组织成读脉冲/位平面，控制阵列读写时序，采集 ADC 并形成返回数据。
- RRAM：用电导状态保存权重，通过电压驱动产生并汇加列电流。

因此，现有代码不能说明“SLNR 在 RRAM 中计算”。RRAM 加速的是形成 `HF` 所需的实数矩阵乘法；SLNR 选择仍由 Python/NumPy 完成。

## 4. 算法权重到底是什么

`BF_Memristor.py` 中 `quantize_complex()` 对复数码本的实、虚部独立量化。`nb_w=2` 时量化幅度上限为 1，所以 `Fr`、`Fi` 的元素为 `-1/0/+1`。

复数乘法被拆成四个实数 MVM：

$$
\mathrm{Re}\!\left(HF\right)
= H_{\mathrm{r}}F_{\mathrm{r}}-H_{\mathrm{i}}F_{\mathrm{i}}
$$

$$
\mathrm{Im}\!\left(HF\right)
= H_{\mathrm{r}}F_{\mathrm{i}}+H_{\mathrm{i}}F_{\mathrm{r}}
$$

所以写入 RRAM 的权重，在算法上代表“某根发射天线对某个候选波束码字的实部或虚部系数”。它决定该天线信号在对应候选波束中的符号和相对幅度，不是直接写入一个射频相移电压。

## 5. 为什么旧代码会出现 7、8、9

SDK 的 `set_weight_int4()` 接收有符号整数 `[-8,7]`，随后统一加 8，再交给底层写入：

```text
SDK参数 -8 ... +7  ->  芯片目标状态码 0 ... 15
```

因此旧的直接三值写法是：

```text
算法 -1 / 0 / +1
SDK  -1 / 0 / +1
内部状态 7 / 8 / 9
```

`7/8/9` 只是由 SDK 的 `+8` 偏置得到的相邻状态码，并不是波束赋形理论要求的物理值。相邻状态间隔小，器件编程误差、读噪声和 ADC 量化很容易使三类重叠。

当前端点差分写法改为：

```text
q = +1 -> SDK(+7,-8) -> 内部状态(15,0)
q =  0 -> SDK(-8,-8) -> 内部状态(0,0)
q = -1 -> SDK(-8,+7) -> 内部状态(0,15)
```

理想列差分别为 `+15/0/-15`，再除以 15 恢复 `+1/0/-1`。这样利用了最大可用状态间隔，不必再映射回 `7/8/9`。

对应实现位于 `beamforming_working/endpoint_weight_experiment.py` 的 `encode_endpoint()`。

## 6. 权重写入：代码如何变成编程电压

调用链为：

```text
encode_endpoint()
  -> SDKArray.set_weight_int4()
  -> 有符号码 + 8
  -> SDKArray.set_weight()
  -> BaseAPI.elemem_block_write_weight()
  -> libBaseApi.so: ElememDev_BlockProgram()
  -> FPGA/板级电路执行编程与校验
```

`BaseAPI.devInit()` 设置的板级电压包括：

- 读出/钳位相关：`VBLMid=2.5 V`、`VBLNeg=2.598 V`、`VBLPos=2.399 V`、`VSLClamp=2.5 V`、`VDDLV=1.799 V`。
- SET 编程：`VBL=2.814 V`、`VWL=1.5 V`。
- RESET 编程：`VSL=4.298 V`、`VWL=4.0 V`。
- FORM：`VBL=4.556 V`、`VWL=1.871 V`。

这些数值由 `He100_sdk/base_api.py` 中 `devInit()` 给出，并通过 `cfgDAC()` 写入 DAC；`He100_sdk/global_func.py` 用

$$
\mathrm{DACCode}
= \left\lfloor V \times \frac{65535}{5}\right\rfloor
$$

把 0～5 V 转成 16 位 DAC 码。

必须注意：Python 只提交目标状态和 `prog_cycle`。每个单元究竟接受多少次 SET/RESET 脉冲、何时停止以及内部校验判据，封装在 `libBaseApi.so` 的 `ElememDev_BlockProgram()` 中，单凭当前 Python 源码无法完整还原。

## 7. “实际权重”读回的物理含义

`get_weight_int4()` 调用底层读权重后减 8，返回的是离散状态码的有符号表示；它不是以西门子为单位的实测电导，也不是以安培为单位的读电流。

所以阶段 1 CSV 的正确解释是：

- `target`：期望写入的离散状态码；
- `actual/readback`：芯片读回后判定的离散状态码；
- `difference`：相邻正、负列读回码之差；
- `actual_normalized`：差分除以 15 后的等效算法权重。

底层写入打印的 `mapping success rate` 是编程 API 的成功统计，不能替代独立的写后读回比较。现有实验再次调用 `get_weight_int4()` 并保存三次读回，这个验收思路是正确的。

## 8. 加电压、读电流：Python 层能确认到哪里

`endpoint_mvm_stage2.py` 的核心调用为：

```python
array.calculate(
    part,
    addr=[row0 + r, col0, hr, phys_cols],
    it_time=8,
    data_type=7,
    expand_mode=1,
    ret_mode=0,
)
```

可确认的含义：

- `part` 是 int8 输入激励码；`data_type=7` 对应 `[-128,127]`。
- `expand_mode=1` 表示输入按位展开。
- `it_time` 控制读出积分/脉冲时序参数。
- `ret_mode=0` 返回经底层处理和累加的 `int32` 数字结果。
- 底层 `ElememDev_CalcArray()` 接收 int8 字节流并返回各物理列的数字输出。

不能仅凭当前 Python 代码确认：

- `x=127` 在每一个位平面上对应多少伏；
- 单元电导的绝对值与单位；
- 每列汇加电流的安培值；
- ADC 的绝对电流—码值传递函数。

这些映射位于编译后的 `libBaseApi.so`、FPGA bitstream/RTL 以及板级模拟前端中。当前 `ret_mode=0` 的结果是 `int32` 累加码，不能直接称为“ADC 读出的电流值（A）”。若后续要得到绝对电压和绝对电流，必须补充底层源码、RTL、硬件手册或用外部仪器标定。

## 9. 当前 MVM 误差抑制机制

一次端点 MVM 的实际计算顺序是：

1. 把行方向按 `seg_h` 分段，限制一次参与求和的单元数，降低列电流和 ADC 饱和风险。
2. 对输入 `+x` 读一次，计算相邻物理列 `y_+-y_-`。
3. 对输入 `-x` 再读一次，同样计算列差。
4. 计算反极性结果：

$$
y_{\mathrm{anti}}
= \frac{
\left(y_{+}-y_{-}\right)_{+x}
-\left(y_{+}-y_{-}\right)_{-x}
}{2}
$$

5. 将各行段的部分结果相加。
6. 重复读取并取平均，抑制随机噪声。

各手段针对的误差不同：

- 端点双列差分：表示正负权重，并抵消双列共有的共模偏置。
- `+x/-x` 反极性差分：抑制输入无关偏置和部分偶对称误差。
- `seg_h`：控制模拟动态范围；它不是普通的软件分块参数。
- 多读平均：降低随机读噪声，不能消除固定增益误差。
- 软件增益校准：补偿列间或区域间的系统增益偏差。

## 10. 四个复数矩阵如何占用 RRAM

码本规模为 `Nt=Nc=128`，一个三值矩阵使用端点双列表示时，每批 64 个逻辑码字对应 128 个物理列。

全驻留脚本把四个 128×128 逻辑矩阵区放在同一块 576×128 阵列的四段行区域：

```text
Fr 第0批: rows   0..127, cols 0..127
Fi 第0批: rows 128..255, cols 0..127
Fr 第1批: rows 256..383, cols 0..127
Fi 第1批: rows 384..511, cols 0..127
```

每一区域保存 64 个码字，每个码字占相邻两列。四个区域共用 512 行，阵列 576 行，因此行容量足够；128 个码字通过上下两批完整驻留，不需要在 SLNR 交换过程中反复改写权重。

早期 `endpoint_weight_experiment.py` 使用“分两批覆盖同一区域”的布局，只适合阶段 1 写入测试；`full_resident_adaptive_run.py` 的四区域布局才是完整 128 码字常驻方案。

## 11. 人工核查发现的代码风险

### 11.1 主参考脚本仍是旧直写路径

`BF_Memristor.py` 的 `store_codebook()` 仍把 `Fr/Fi` 直接写入单列状态，没有采用端点双列编码。它可作为算法参考，但不应再作为最终 RRAM 实验入口。

### 11.2 函数参数被硬覆盖

`BF_Memristor.py::run_simulation()` 内部直接执行：

```python
nb_h, nb_w, nb_slnr = 8, 2, 16
```

这会覆盖调用者传入的位宽，紧随其后的 `if nb_h is None` 等判断失效。正式整理时应删除硬覆盖并由参数/配置文件统一控制。

### 11.3 SDK 的位数字段与范围注释不一致

`sdk_array_newsystem.py` 声明 `output_bits=3`、`weight_bits=3`，相邻注释和实际接口却使用 `0..15`。四位状态范围需要 4 bit，这很可能是陈旧元数据或命名误导，不能据此认定 ADC 只有 3 bit。

### 11.4 当前硬件 ADC 校准默认关闭

实验脚本使用 `SDKArray(chip_id=1, adc_cal_en=0)`。因此 SDK 内置硬件 ADC 校准路径没有启用；后续结果改善主要依靠端点差分、反极性读、分段、重复平均及 Python 软件校准。

### 11.5 `get_weight()` 存在 NumPy 兼容风险

多次读权重的分支使用了已废弃的 `np.float`。旧板端 NumPy 可能仍能运行，但升级环境后可能报错，应改为 `float` 或 `np.float64`。

### 11.6 不应把所有返回量都称为 ADC 电流

`ret_mode=0` 返回的是底层按位展开并累加后的 `int32` 结果。要研究 ADC 原始码分布，应明确使用 `ret_mode=1` 的维度和含义，并用已知输入/负载做标定；即便如此，它仍是数字码而不是自动带安培单位的电流。

## 12. 后续人工核查顺序

只围绕“RRAM 结果尽量等于 CPU 整数 MVM”推进：

1. 固定已通过验收的端点权重，不再把权重写入误差和读出误差混在同一轮。
2. 用单行、单列、单码字的稀疏输入确认符号、列顺序、地址和差分方向。
3. 扫描输入幅值、`seg_h`、`it_time`，同时保存 `ret_mode=1` 原始读码和 `ret_mode=0` 累加结果，寻找饱和区与低信噪比区。
4. 对固定输入重复读取，分离随机噪声与固定偏差。
5. 用 CPU 的精确整数点积作为唯一金标准，报告相关系数、NRMSE、增益、偏置、饱和比例和符号错误率。
6. 只有当 MVM 验收通过后，再观察误差如何传播到 SLNR 边界和交换选择；SLNR 自适应补读是下游容错，不应替代模拟 MVM 本身的校准。

## 13. 关键源码索引

- `beamforming_working/BF_Memristor.py`：量化、旧权重写入、复数 MVM、SLNR/Sum-rate 算法上下文。
- `beamforming_working/endpoint_weight_experiment.py`：三值权重的端点双列编码与写后读回。
- `beamforming_working/endpoint_mvm_stage2.py`：分段、相邻列差分、反极性读取和重复平均。
- `beamforming_working/full_resident_adaptive_run.py`：四区域、128 码字全驻留方案。
- `He100_sdk/sdk_array_newsystem.py`：有符号码到 `0..15` 的转换、权重读写与 `calculate()` 参数。
- `He100_sdk/base_api.py`：动态库调用、板级初始化电压、BlockProgram 和 CalcArray 接口。
- `He100_sdk/global_func.py`：电压到 DAC 码转换。

## 14. 证据等级

- 已由 Python 源码直接确认：权重编码、地址布局、SDK `+8` 映射、编程入口、电压配置、calculate 参数、差分公式、CPU/FPGA/RRAM 软件边界。
- 由电路原理推断但尚未用仪器确认：端点差分对共模误差的抵消程度、反极性差分对偶对称非线性的抑制效果。
- 当前源码无法确认：每个 int8 位平面的实际行电压、绝对电导、列电流安培值、ADC 电流—码值曲线以及底层逐脉冲编程算法。
