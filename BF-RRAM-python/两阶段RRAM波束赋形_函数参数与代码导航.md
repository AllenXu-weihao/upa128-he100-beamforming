# 两阶段 RRAM 波束赋形：函数、参数与代码导航

> 目的：把“代码写了什么”直接对应到“通信上做什么”和“RRAM 上做什么”。  
> 已验证基准：2026-09-14 板上代码快照及第二阶段完整实验脚本。  
> 已验证改进版：2026-09-15 `915_1`，已经同步到 HE-100 并完成重新编程与重复实验。  
> 阅读原则：先看主链路，再查函数卡片；历史 `_exp2_*` 文件只用于追溯参数演变。

关联阅读：[[波束赋形代码科普_从128天线到RRAM计算]]、[[端点差分权重写入]]、[[RRAM模拟计算误差_实验设计]]。

## 1. 先看版本状态，再沿一条主链阅读

工程中保留了历史代码和多个已验证版本。它们不是多套同等有效的完整方案。当前应当只沿下面这条两阶段主链理解实验：

```mermaid
flowchart LR
    A[第一阶段<br/>RRAM计算 H·F] --> B[CPU执行<br/>SLNR与用户—码字选择]
    B --> C[第二阶段<br/>RRAM计算 F_sel·s]
    C --> D[CPU恢复 F_eff<br/>统一功率并计算Sum-rate]
```

### 1.1 版本状态：先判断代码能不能作为实验依据

#### 已验证基线：`914`

- 日期：2026-09-14；
- 状态：已经在 HE-100 上执行并保存完整结果；
- 第二阶段成功脚本快照：`板上代码/20260914_2321_HE100_二阶段RRAM预编码/script.py`；
- 对应结果：同目录中的 `summary.json`、`README_实验总结.md` 及各级原始数组；
- 用途：复现实验、解释昨晚结果和比较后续改进；
- 原则：保持冻结，不用后续修改覆盖这份脚本和结果。

#### 已验证改进版：`915_1`

- 日期：2026-09-15；
- 状态：已经同步到 HE-100，完成四区重新编程、写后读回审核、标定和每个幅度三次 `F_sel·s` 实验；
- 修改内容：修复 `run_simulation()` 参数覆盖，并把第二阶段写入审核改为“三值判决 + 连续权重误差”双重标准；
- 结果：推荐幅度 24，实际 RRAM 预编码平均 Sum-rate 为 `38.1468797191 bit/s/Hz`，波束矩阵 NRMSE 为 `12.6536977%`；
- 本地结果：`板上代码/20260915_1650_HE100_915_1_二阶段RRAM预编码/`；
- 原则：`914` 继续作为冻结基线；`915_1` 是当前已部署、已验证工作版本，两个版本的脚本和结果不得互相覆盖。

### 1.2 当前实验主链：只有两个 RRAM 计算阶段

#### 第一阶段：RRAM 计算 `H·F`，CPU 负责选择

核心代码：

- `endpoint_mvm_stage2.py`：相邻双列差分 MVM 的底层算子；
- `full_resident_*`：四区域常驻的 128 码字测量方案；
- `adaptive_*`、`repeatability_*`：读出、选择和重复性实验编排。

数据流：

```text
16×128 信道 H
        + 128×128 候选码本 F
        ↓
RRAM 测得 16×128 的 H·F
        ↓
CPU 执行 SLNR 和交换选择
        ↓
8名用户 + 与其一一对应的8个码字
```

这一阶段的 RRAM 输出用于“选择谁、使用哪个波束”，还不是最终发射信号。

#### 第二阶段：RRAM 计算 `F_sel·s`，CPU 负责验收

已验证脚本：`板上代码/20260914_2321_HE100_二阶段RRAM预编码/script.py`

数据流：

```text
选中的 128×8 预编码矩阵 F_sel
        + 8×T 正交导频/发送符号 s
        ↓
RRAM 实际计算 128×T 的 F_sel·s
        ↓
CPU 由已知导频恢复 128×8 的 F_eff
        ↓
统一总发射功率，计算SINR和Sum-rate
```

第二阶段只使用行 `512..543` 的四个 `8×128` 区域：`Wr0/Wi0/Wr1/Wi1`。它不会覆盖第一阶段位于行 `0..511` 的完整码本。

### 1.3 历史参考代码：能帮助理解，但不要作为当前入口

#### `BF_Memristor.py`：早期直接权重基线

来源：`板上代码/20260914_HE100_RRAM_代码快照/beamforming_working/BF_Memristor.py`

- `Fr` 和 `Fi` 直接写成单列 int4 权重；
- `store_codebook()` 只使用两个 `128×128` 区域；
- 不包含当前采用的相邻双列端点编码；
- 适合理解信道、量化、复数 MVM、SLNR 和 Sum-rate；
- 不能作为当前四区域端点差分实验的写入入口。

#### `full_endpoint_beamforming_run.py`：早期顺序覆盖方案

该脚本用两个 64 码字批次顺序覆盖同一地址。后续四区域常驻方案才同时使用 `Fr0/Fi0/Fr1/Fi1`。阅读结果时必须查看 `metadata.json` 中的布局和地址，不能只凭文件名中的 `full128` 判断驻留状态。

### 1.4 文件使用规则

```text
解释昨晚实验       → 只使用 914 冻结脚本和 914 结果
理解算法框架       → 阅读 BF_Memristor.py，但不把它当作当前硬件入口
理解差分MVM        → 阅读 endpoint_mvm_stage2.py
理解完整硬件链路   → 第一阶段结果 + 914 第二阶段 script.py
使用当前改进版     → 使用 915_1 冻结代码及对应结果，不与914结果混算
```

以后每次正式实验都应同时保存：脚本副本、脚本 SHA256、参数、RRAM 地址、权重读回、MVM 原始输出、最终结果以及唯一运行标签。

## 2. 一眼看懂主调用链

```mermaid
flowchart TD
    A[umi_sc_channel 生成 H] --> B[quantize_complex 量化 H 和 F]
    B --> C[endpoint_encode 双列端点编码]
    C --> D[set_weight_int4 写入并 get_weight_int4 读回]
    D --> E[endpoint_pair_mvm 实数差分 MVM]
    E --> F[complex_hf_resident64 四次实 MVM 合成 H·F]
    F --> G[slnr_swap_select 选择用户和码字]
    G --> H[形成 128×8 的 F_sel]
    H --> I[program_and_verify 写第二阶段权重]
    I --> J[calibrate_tiles 分区域标定]
    J --> K[rram_complex_precoding 实测 F·s]
    K --> L[estimate_beamformer 恢复 F_eff]
    L --> M[normalized_total_power 统一功率]
    M --> N[rate_details 计算 SINR 和 Sum-rate]
```

## 3. 全局参数字典

### `Nt = 128`

发射天线数。它决定：

- 信道矩阵 `H` 有 128 列；
- 每个波束码字有 128 个复权重；
- 第一阶段每次内积长度为 128；
- 第二阶段最终产生 128 路天线信号。

### `Nc = 128`

候选波束码字数。码本 `F` 的形状是 `128×128`，每一列是一套完整天线权重。

### `B = 16`

候选用户数。信道 `H` 的形状为 `16×128`。

### `K = 8`

本轮最终选择的用户和数据流数量。选择后的预编码矩阵 `F_sel` 为 `128×8`。

### `nb_h = 8`

信道实部和虚部的算法量化位宽。量化后通过 `data_type=7` 作为 signed int8 输入阵列。

### `nb_w = 2`

码本实部和虚部的算法量化位宽，得到三值 `-1/0/+1`。它不等于物理存储只有 2 bit；三值随后通过 int4 SDK 端点 `+7/-8` 写入。

### `nb_slnr = 16`

SLNR 定点指标的小数缩放位数，代码使用 `q=1<<16`。它影响 CPU 定点评分，不影响 ADC 位宽。

### `chip_id = 1`

使用第二片 RRAM。工程默认以 0 为第一片、1 为第二片。

### `prog_cycle`

SDK 编程循环上限。早期默认 40，当前关键端点实验使用过 480。增加周期不保证误差单调下降，必须写后读回验证。

### `it_time`

传给硬件 `calculate()` 的积分/时序控制参数。CPU 仿真路径不会按它缩放结果。它不是 Python 层明确标注单位的“微秒”。

### `seg_h = 8`

把长度 128 的输入内积分成 16 段，每段进入阵列，结果在数字域相加。用于控制单次模拟累加规模和 ADC 工作点。

### `data_type = 7`

SDK signed int8 输入模式，合法输入范围为 `-128..127`；反相读为了避免 `-(-128)=128`，当前端点函数把输入限制为 `-127..127`。

### `expand_mode = 1`

SDK 位展开。物理 ADC 每次仍是 4 bit，底层多次转换和数字重构后的公开输出容器为 int32。

## 4. HE-100 阵列接口函数

来源：`BF_Memristor.py`。

### `MemristorArrayHE100(use_hw=None, chip_id=1)`

```python
MemristorArrayHE100(use_hw=None, chip_id=DEFAULT_CHIP_ID)
```

作用：统一包装真实 HE-100 和 CPU 数字仿真。

参数：

- `use_hw=None`：自动判断 SDK 是否可用；`True` 强制真实硬件，`False` 使用内存矩阵仿真；
- `chip_id=1`：选择第二片 RRAM。

关键属性：阵列逻辑范围 `576×128`，权重码范围 `-8..+7`。

### `set_weight_int4(weight, addr, prog_cycle=40)`

```python
array.set_weight_int4(weight, addr, prog_cycle=40)
```

作用：把目标 int4 权重写入指定矩形区域。

参数：

- `weight`：二维整数矩阵，形状必须等于地址中的 `(h,w)`；
- `addr=[row0,col0,h,w]`：起始行、起始列、区域高度和宽度；
- `prog_cycle`：编程循环上限。

内部行为：先把权重裁剪到 `-8..+7`。真实硬件调用 SDK；CPU 模式只写入内存矩阵。

物理意义：要求编程控制器把阵列单元调到目标状态。Python 层没有给出每个单元实际写脉冲电压序列。

### `get_weight_int4(addr)`

```python
actual = array.get_weight_int4(addr)
```

作用：读回指定区域的权重码。

返回：形状为 `(h,w)` 的矩阵。端点差分方案还需要执行：

```python
d = actual[:, 0::2] - actual[:, 1::2]
```

读回码不是直接测得的欧姆值；它包含器件状态与 SDK 读出解码。

### `calculate(xin, addr, it_time=1, data_type=7, expand_mode=1)`

```python
output = array.calculate(
    xin,
    addr,
    it_time=1,
    data_type=7,
    expand_mode=1,
)
```

作用：在指定 RRAM 窗口执行矩阵乘加。

参数：

- `xin`：形状 `(h,)` 或 `(samples,h)`；
- `addr`：权重矩阵窗口 `[row0,col0,h,w]`；
- `it_time`：硬件积分/时序参数；
- `data_type=7`：signed int8；
- `expand_mode=1`：位展开。

返回：单输入时形状 `(w,)`，批输入时形状 `(samples,w)`。在端点布局下，这还是物理列输出，必须相邻列做差后才得到逻辑 MVM。

## 5. 码本、信道和量化函数

### `mround(x)`

```python
mround(x)
```

作用：MATLAB 风格四舍五入，正负数都按“绝对值加 0.5 后取整，再恢复符号”。

### `quantize_complex(x, bits, scale=None)`

```python
quantize_complex(x, bits, scale=None)
```

作用：把复数矩阵实部和虚部分别量化为有符号整数。

参数：

- `x`：复数信道或复数码本；
- `bits`：算法量化位宽；
- `scale`：浮点值到整数的比例。省略时由实部、虚部共同最大绝对值确定。

返回：

```python
{
    "real": 整数量化实部,
    "imag": 整数量化虚部,
    "scale": 浮点恢复比例,
}
```

重要区别：`bits=2` 产生三值 `-1/0/+1`；随后仍通过 int4 SDK 写端点。

### `steering(nt, u)`

```python
steering(nt, u)
```

作用：生成长度为 `nt` 的阵列导向向量。

- `nt`：天线数；
- `u`：裁剪到 `(-1,1)` 的空间频率。

返回向量的范数约为 1。

### `pathloss(...)` 与 `umi_sc_channel(...)`

```python
pathloss(d2d, d3d, fc, h_bs, h_ut, is_los, rng)

umi_sc_channel(b, nt, fc, cfg, rng)
```

作用：生成 UMi 场景的路径损耗、LOS/NLOS 和多径窄带信道。

`umi_sc_channel()` 的关键参数：

- `b`：候选用户数，当前为 16；
- `nt`：天线数，当前为 128；
- `fc`：载频，当前为 `3.5e9 Hz`；
- `cfg`：基站高度、终端高度、距离、扇区和路径数范围；
- `rng`：固定随机种子对应的 NumPy 随机数生成器。

返回：`H` 的形状是 `(b,nt)`，以及用户距离和 LOS 标记。

## 6. 早期直接权重 MVM 函数

这些函数可以解释算法，但不是当前端点差分主入口。

### `store_codebook(array, Fr, Fi, prog_cycle=40)`

```python
store_codebook(array, Fr, Fi, prog_cycle=40)
```

作用：把 `Fr` 写到 `[0,0,Nt,Nc]`，把 `Fi` 写到 `[Nt,0,Nt,Nc]`。

限制：每个三值只占一列，没有执行端点双列展开。当前四区域端点实验不能直接使用这个布局。

### `calculate_tiled(array, x, addr, it_time=1, expand_mode=1, seg_h=None, col_w=None)`

作用：把大 MVM 沿输入行和输出列切成小窗口。

参数：

- `seg_h=None`：默认使用整个输入高度；设为 8 时分 8 行累加；
- `col_w=None`：默认一次读取全部输出列；
- 其余参数传给 `array.calculate()`。

返回：各行段累加、各列块拼接后的物理列输出。

### `mvm_hf(array, Hr, Hi, addr_fr, addr_fi, ...)`

```python
mvm_hf(
    array, Hr, Hi, addr_fr, addr_fi,
    it_time=1, expand_mode=1,
    seg_h=None, col_w=None,
)
```

作用：完成复数 `H·F`：

$$
\operatorname{Re}(HF)=H_rF_r-H_iF_i
$$

$$
\operatorname{Im}(HF)=H_rF_i+H_iF_r
$$

返回 `(mac_r, mac_i)`，形状均为 `(用户数,码字数)`。

限制：内部使用 `calculate_tiled()`，没有端点相邻列差。端点布局应使用下一节的函数。

## 7. 当前端点差分 MVM 函数

来源：`endpoint_mvm_stage2.py`。

### `endpoint_pair_mvm(...)`

```python
endpoint_pair_mvm(
    array,
    x,
    addr,
    *,
    it_time=8,
    seg_h=8,
    repeats=2,
    batch_size=128,
    antipodal=True,
)
```

这是当前最重要的实数 RRAM MVM 函数。

参数：

- `array`：真实 `SDKArray`；
- `x`：整数输入，形状 `(samples,rows)`；
- `addr`：端点权重区域；物理列数必须为偶数；
- `it_time=8`：硬件积分/时序参数；
- `seg_h=8`：沿内积长度分段；
- `repeats=2`：完整 MVM 重复次数，最后取均值；
- `batch_size=128`：一次送入的样本数量，不是阵列行段长度；
- `antipodal=True`：同时读取 `x` 与 `-x`。

内部最关键的三步：

```python
yp = array.calculate(x, ...)
dp = yp[:, 0::2] - yp[:, 1::2]

yn = array.calculate(-x, ...)
dn = yn[:, 0::2] - yn[:, 1::2]

result = (dp - dn) / 2
```

返回形状：`(samples, physical_cols/2)`。例如地址宽度为 128 时返回 64 个逻辑码字输出。

注意：这里减的是两物理列的 MVM/ADC 输出；权重审核时减的是两列 `get_weight_int4()` 读回码。索引相同，物理量不同。

### `complex_hf_resident64(...)`

```python
complex_hf_resident64(
    array,
    hr,
    hi,
    *,
    calibration=None,
    it_time=8,
    seg_h=8,
    repeats=2,
    batch_size=128,
    addr_fr=(0,0,128,128),
    addr_fi=(128,0,128,128),
)
```

作用：使用一对 `Fr/Fi` 端点区域，为 64 个常驻码字计算复数 `H·F`。

输入：

- `hr/hi`：信道实部和虚部，通常形状 `16×128`、dtype int8；
- `calibration`：可选的实部、虚部斜率和截距；
- `addr_fr/addr_fi`：当前 64 个码字所在区域。

内部调用 `endpoint_pair_mvm()` 四次：

```text
Hr·Fr
Hi·Fi
Hr·Fi
Hi·Fr
```

最后返回形状 `16×64` 的复数响应。

## 8. SLNR 与用户—码字选择函数

这些函数在 CPU/Python 上执行。

### `slnr_metric_q(ps, noise_power, q_bits)`

```python
slnr_metric_q(ps, noise_power, q_bits)
```

作用：从用户—码字功率矩阵计算定点 SLNR 指标。

- `ps`：形状 `(候选用户数,码字数)` 的非负功率；
- `noise_power`：与整数功率同标度的噪声；
- `q_bits`：定点缩放位数。

每个用户—码字的分子是该用户信号功率，分母是该码字对其他用户的泄漏加噪声。

### `assign_codes(p, users, alpha, noise_power, q_bits)`

作用：在给定用户集合下，为每名用户分配码字。

- `p`：完整 `B×Nc` 功率矩阵；
- `users`：当前用户编号数组；
- `alpha=0.8`：用于限制过于接近/冲突候选码字的阈值；
- `noise_power`：整数噪声；
- `q_bits=16`：定点评分精度。

返回：与 `users` 一一对应的 `codes`，以及这组分配的 SLNR 总评分。

### `slnr_swap_select(p, k, alpha, noise_power, max_pass, q_bits)`

```python
slnr_swap_select(p, k, alpha, noise_power, max_pass, q_bits)
```

作用：先挑选 `k` 名初始用户，再尝试用候选用户替换当前用户，只接受评分提升的交换。

返回：

```python
users, codes, score
```

当前参数通常为：`k=8`、`alpha=0.8`、`max_pass=1`、`q_bits=16`。

它是启发式算法，不保证找到全局最优。因此另一组 RRAM 配对的理想 Sum-rate 偶尔高于原 CPU 配对并不矛盾。

## 9. Sum-rate 函数

### `calc_sum_rate(h, w, noise_w, p_stream_w)`

```python
calc_sum_rate(h, w, noise_w, p_stream_w)
```

来源：`BF_Memristor.py`。返回一个浮点 Sum-rate。

- `h`：选中用户信道，形状 `8×128`；
- `w`：预编码矩阵，形状 `128×8`；
- `noise_w`：每名用户的噪声功率，单位 W；
- `p_stream_w`：每路数据功率，当前总功率 1 W 时为 `1/8 W`。

### `rate_details(h_selected, w, noise_w, p_stream_w)`

来源：第二阶段 `script.py`。与 `calc_sum_rate()` 使用同一物理口径，但额外保存：

- `effective_channel = H_selected @ W`；
- 每路期望信号功率；
- 每路多用户干扰功率；
- 每路 SINR；
- 每路速率；
- 总 Sum-rate；
- 波束矩阵 Frobenius 总功率。

它更适合正式实验报告，因为可以逐流核查结果为什么升高或下降。

## 10. 第二阶段 F·s 函数

来源：`板上代码/20260914_2321_HE100_二阶段RRAM预编码/script.py`。

### `hadamard(order)`

```python
hadamard(order)
```

作用：递归生成元素为 `±1` 的 Hadamard 矩阵。当前 `order=8`，为 8 路数据提供正交导频。

### `endpoint_encode(q)`

```python
endpoint_encode(q)
```

作用：把二维三值矩阵的每个逻辑列扩成两个物理列：

```text
+1 → [+7,-8]
 0 → [-8,-8]
-1 → [-8,+7]
```

输入必须只含 `-1/0/+1`，输出物理列数翻倍。

### `normalized_columns(w)`

```python
normalized_columns(w)
```

作用：让每个波束列的二范数为 1。8 列时总 Frobenius 功率为 8。

### `normalized_total_power(w, streams=8)`

```python
normalized_total_power(w, streams=8)
```

作用：只统一整个矩阵总功率：

$$
W\leftarrow W\frac{\sqrt{8}}{\lVert W\rVert_F}
$$

它保留 RRAM 造成的各流相对幅度差，比逐列归一化更适合评估真实硬件预编码。

### `complex_metrics(reference, estimate)`

```python
complex_metrics(reference, estimate)
```

作用：比较目标复矩阵和估计复矩阵，返回：

- `complex_nrmse`；
- 去均值后的复相关性；
- 最大绝对误差。

### `decode_endpoint_difference(...)` 与 `weight_audit(...)`

```python
decode_endpoint_difference(
    difference,
    positive_threshold=10,
    zero_threshold=5,
)

weight_audit(
    actual,
    target,
    positive_threshold=10,
    zero_threshold=5,
    grade_a_tolerance=1,
    grade_b_tolerance=2,
)
```

`915_1` 不再把差值必须精确等于 `+15/0/-15` 作为唯一标准。它先计算相邻物理列读回码之差：

```python
actual_diff = actual[:, 0::2] - actual[:, 1::2]
```

再按保护区间恢复三值权重：

```text
d > +10     -> +1
abs(d) < 5  ->  0
d < -10     -> -1
其余        -> uncertain
```

审核同时输出：

- `logical_correct_rate`：三值分类正确率；
- `uncertain_rate`：落入保护区间的比例；
- `clear_wrong_rate`：被明确分到错误三值的比例；
- `continuous_weight_nrmse`：把差值除以 15 后，与目标三值比较的连续误差；
- `grade_a_rate`：差值距离目标不超过 1 码的比例；
- `grade_b_rate`：差值距离目标不超过 2 码的比例；
- `exact_pair_error_rate`：保留的旧精确差值指标，只用于历史诊断。

### `program_and_verify(array, key, target, addr, out_dir, args)`

作用：对 `Wr0/Wi0/Wr1/Wi1` 中的一块执行“写入—多次读回—中位数—误差审核”，最多重复编程指定次数。

关键参数来自命令行：

- `prog_cycle=480`；
- `max_program_attempts=3`；
- `weight_readbacks=3`；
- `max_logical_fail_rate=0.01`；
- `max_clear_wrong_rate=0.001`；
- `max_weight_nrmse=0.03`；
- `min_grade_b_rate=0.99`。

只有四项条件同时满足才接受该区域；否则最多重新编程三次，最终仍不满足则中止后续模拟计算。`915_1` 的四个区域均在第一次编程后通过。

### `read_tile(array, x, key, args)`

作用：按照第二阶段固定地址调用 `endpoint_pair_mvm()`。

内部固定：

```text
seg_h=8
batch_size=128
antipodal=True
```

`it_time` 和重复次数取自命令行。

### `fit_columns(raw, ideal)` 与 `apply_fit(raw, fit)`

```python
fit_columns(raw, ideal)
apply_fit(raw, fit)
```

作用：为每个逻辑输出列分别拟合：

$$
y_{\mathrm{ideal}}=a_jy_{\mathrm{raw}}+b_j
$$

它能够修正固定的列增益和偏置，但不能完整修正饱和、输入相关非线性和随机噪声。

### `calibrate_tiles(array, q_tiles, out_dir, args)`

作用：为 `Wr0/Wi0/Wr1/Wi1` 四块分别生成训练和验证输入，实测原始 MVM，拟合逐列斜率与截距，并报告验证集 NRMSE。

当前内部条件：

- 训练样本 160；
- 验证样本 80；
- 输入幅度候选 `8、16、24、32、48`；
- 三值符号概率 `[-1,0,+1]=[0.4,0.2,0.4]`。

### `rram_complex_precoding(array, pilot, amplitudes, fits, out_dir, args)`

作用：让 RRAM 真正执行复数 `F_sel·s`。

参数：

- `pilot`：8 路正交复导频，形状 `8×T`；
- `amplitudes`：8 路各自的整数输入幅度；
- `fits`：四区域逐列标定参数；
- `out_dir`：保存输入、原始输出和 RRAM 天线输出；
- `args`：积分时间、重复次数等硬件条件。

内部对天线前 64 路和后 64 路分别执行四次实 MVM，再拼成 `128×T` 的复数 `rram_tx`。

### `estimate_beamformer(xhat, base_pilot)`

```python
estimate_beamformer(xhat, base_pilot)
```

输入：

- `xhat`：RRAM 实测天线输出，形状 `128×T`；
- `base_pilot`：已知正交导频，形状 `8×T`。

恢复：

$$
\widehat F_{\mathrm{eff}}
=X_{\mathrm{RRAM}}S^{\mathrm H}
\left(SS^{\mathrm H}\right)^{-1}
$$

返回包含写入、模拟计算、ADC、差分和标定残差的 `128×8` 有效预编码矩阵。

## 11. 第二阶段命令行参数

```text
--execute                  真正操作硬件；不加时只检查布局
--run-label 20260915_1     写入结果目录和元数据的运行标签
--chip-id 1                第二片 RRAM
--prog-cycle 480           单次编程周期
--max-program-attempts 3   每块最多编程次数
--weight-readbacks 3       每次写后权重读回次数
--positive-threshold 10    差值大于10判为+1，小于-10判为-1
--zero-threshold 5         差值绝对值小于5判为0
--grade-a-tolerance 1      A级连续差值允许偏离目标1码
--grade-b-tolerance 2      B级连续差值允许偏离目标2码
--max-logical-fail-rate 0.01  最大逻辑失败率1%
--max-clear-wrong-rate 0.001 最大明确错判率0.1%
--max-weight-nrmse 0.03    最大连续权重NRMSE 3%
--min-grade-b-rate 0.99    B级权重比例至少99%
--it-time 8                calculate 积分/时序参数
--read-repeats 2           每个 RRAM MVM 重复次数
--pilot-block-repeats 8    Hadamard 导频块重复数
--trials-per-amplitude 3   每个输入幅度重复实验数
--amplitudes 8,16,24,32,48 输入幅度扫描
--seed 20260914            标定随机种子
```

当前代码限制幅度为 `1..63`，这是为了给 int8 反相输入保留安全范围。

## 12. `run_simulation()` 的版本差异

早期 `BF_Memristor.py` 的签名看起来允许传入：

```python
run_simulation(..., nb_h=None, nb_w=None, nb_slnr=None, ...)
```

`914` 快照在函数体内直接执行：

```python
nb_h, nb_w, nb_slnr = 8, 2, 16
```

所以调用方传入的这三个参数会被覆盖，后面的 `if nb_h is None` 永远不会生效。该问题不影响 `914` 第二阶段脚本，因为它不调用 `run_simulation()`，而且 `8/2/16` 正好是目标配置。

`915_1` 已改为只在调用方没有传值时设置默认值：

```python
if nb_h is None:
    nb_h = 8
if nb_w is None:
    nb_w = 2
if nb_slnr is None:
    nb_slnr = 16
```

因此：

- 解释 `914` 结果时仍以保存条件和旧脚本实际值为准；
- `915_1` 之后调用方传入的量化参数会真正生效；
- 每次实验仍必须在元数据中保存实际参数，不能只看调用语句。

另外，代码注释把 `nb_w=2` 写成“码本/权重 4bit”容易误解。准确说法是：算法量化为 2 bit 有符号范围、实际得到三值；器件接口是 signed int4。

## 13. 当前仍需统一的地方

### 第二阶段审核已经在 `915_1` 同步

文档已经改为：

```text
d > +10 → +1
|d| < 5 → 0
d < -10 → -1
其他 → uncertain
```

第二阶段现在同时检查三值逻辑分类、明确错判、连续权重 NRMSE 和 B 级比例。`exact_pair_error_rate` 只保留为历史诊断，不再单独决定实验能否继续。

`915_1` 实测最差连续权重 NRMSE 为 `2.1864%`，四区逻辑正确率和 B 级比例均为 `100%`，新审核已实际运行并通过。

### 第一阶段脚本存在“顺序覆盖”和“四区常驻”两种布局

每个实验的 `metadata.json` 必须明确写：

```text
layout_mode
Fr0/Fi0/Fr1/Fi1 地址
是否同时常驻128码字
实验结束时最终驻留的是哪一批
```

不能只看文件名中的 `full128` 就推断 128 个码字始终同时在阵列中。

## 14. 如何持续把函数参数写进 Markdown

最可靠的方法分成两层。

### 自动层：从 Python AST 提取事实

每次保存代码快照后，用 Python 的 `ast` 模块提取：

- 文件名和 SHA256；
- 函数名和起始行；
- 完整函数签名；
- 默认参数；
- docstring；
- 命令行 `add_argument()` 默认值。

这一层只回答“代码现在写的是什么”，不要自动猜物理意义。

### 人工层：补充函数卡片

对关键函数人工补充：

- 输入矩阵形状和 dtype；
- 参数单位；
- CPU、FPGA、RRAM 中谁执行；
- 数学公式；
- 输出文件；
- 与前后函数的调用关系；
- 已知陷阱和实验口径。

文档顶部必须写对应脚本哈希或快照日期。代码变更后先重新抽取签名，再人工检查解释。这样既能把函数参数展现出来，也不会让自动文档把错误注释当成真实物理结论。

## 15. 最推荐的阅读顺序

```text
1. endpoint_encode
2. endpoint_pair_mvm
3. complex_hf_resident64
4. slnr_swap_select
5. rate_details
6. program_and_verify
7. calibrate_tiles
8. rram_complex_precoding
9. estimate_beamformer
10. main 中的完整实验编排
```

读每个函数时固定问四个问题：

```text
输入是什么矩阵、形状是什么？
权重当时存在哪个 RRAM 地址？
输出是物理列、差分逻辑列，还是复数合成结果？
这一步的误差最终影响“配对选择”还是“真实发射 Sum-rate”？
```

只要这四个问题能答清楚，代码、硬件和无线物理意义就不会混在一起。
