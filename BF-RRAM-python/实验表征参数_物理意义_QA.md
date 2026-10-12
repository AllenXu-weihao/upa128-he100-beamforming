# HE-100 波束赋形：实验表征参数及物理意义 Q&A

> 本文记录2026-09-11板上实验后的参数问答。目的不是堆指标，而是明确每个指标回答什么问题、不能证明什么，以及它在代码中的上下文。

关联实验：[[experiments/20260911_nt128_h8_w2_it10_14/实验总结]]

## Q1：`mac_r`是什么？

复数矩阵乘法：

$$
HF=(H_r+jH_i)(F_r+jF_i)
$$

其实部为：

$$
\mathrm{mac\_r}=H_rF_r-H_iF_i
$$

代码：

```python
mac_r = Hr @ Fr - Hi @ Fi
```

本实验中结果形状是 `16×128`：

- 16行：16名候选用户；
- 128列：128个候选码字；
- 每个元素：某用户信道与某码字做复数乘加后的实部。

`mac_r`只是复数结果的一半。完整验收还必须保存并比较：

```python
mac_i = Hr @ Fi + Hi @ Fr
power = mac_r**2 + mac_i**2
```

## Q2：`mac_r`数值相关性是什么？

它比较RRAM实部矩阵与CPU整数金标矩阵的整体变化形状是否一致。把两个 `16×128` 矩阵展开为2048对数，计算Pearson相关系数：

$$
\rho=\frac{\sum_i(x_i-\bar{x})(y_i-\bar{y})}
{\sqrt{\sum_i(x_i-\bar{x})^2}\sqrt{\sum_i(y_i-\bar{y})^2}}
$$

代码：

```python
corr = np.corrcoef(mac_r_cpu.ravel(), mac_r_rram.ravel())[0, 1]
```

取值含义：

- `ρ=1`：峰谷、正负和变化趋势完全线性一致；
- `ρ≈0`：没有明显线性关系；
- `ρ=-1`：变化趋势完全相反。

本次结果：

```text
it_time=10：0.8019
it_time=14：0.8655
```

物理意义：`it=14`的输出分布形状比`it=10`更像CPU金标。

### 相关性不能证明数值相等

例如：

```text
CPU  = [100, -200, 300]
RRAM = [ 20,  -40,  60]
```

相关系数仍为1，但RRAM只有CPU的0.2倍。因此相关性必须与增益和误差同时使用。

## Q3：统一增益是什么？

用最小二乘拟合：

$$
y_{RRAM}\approx g\,x_{CPU}
$$

$$
g=\frac{x^Ty}{x^Tx}
$$

代码：

```python
gain = np.sum(cpu * rram) / np.sum(cpu * cpu)
```

本次结果：

```text
it=10：g=0.1584
it=14：g=0.2256
```

物理意义：RRAM返回值的整体幅度明显小于CPU整数MAC。可能与ADC转换比例、积分时间、阵列电导、SDK数字重组及校准有关。

增益不是单纯“错误”；如果稳定且可标定，可以除以 `g` 后再看残余误差。但若不同列、不同输入或不同时间的增益变化很大，就不能用一个常数修正。

## Q4：MAE、RMSE、NRMSE分别表示什么？

### MAE

$$
\mathrm{MAE}=\frac{1}{N}\sum_i|y_i-x_i|
$$

表示平均每个MAC元素相差多少整数计数，容易直观理解。

### RMSE

$$
\mathrm{RMSE}=\sqrt{\frac{1}{N}\sum_i(y_i-x_i)^2}
$$

平方会放大少量大误差，因此对ADC饱和、坏点和异常列更敏感。

### NRMSE

本实验采用CPU金标RMS归一化：

$$
\mathrm{NRMSE}=\frac{\mathrm{RMSE}(y-x)}{\mathrm{RMS}(x)}
$$

它没有量纲，便于比较不同幅度和不同实验。

本次结果：

```text
             MAE       RMSE       NRMSE
it=10       58.1812   243.9787    0.8499
it=14       55.1841   225.4575    0.7853
```

物理意义：`it=14`整体误差较小，但NRMSE仍很高，不能认为RRAM已经数值等价于CPU MAC。

## Q5：为什么既看相关性，又看NRMSE？

二者回答不同问题：

- 相关性：矩阵的相对形状、峰谷位置是否相似；
- NRMSE：实际数值距离是否足够小。

可能出现四种情况：

1. 高相关、低NRMSE：最好，形状和数值都接近；
2. 高相关、高NRMSE：形状接近，但存在增益/偏置；
3. 低相关、低NRMSE：通常只会在动态范围很小的特殊数据出现；
4. 低相关、高NRMSE：RRAM结果不可用。

本次更接近第2种，但去除统一增益后的误差尚未计算。

## Q6：`sum-rate`是什么性能表征？

`sum-rate`是选择出的8名用户的总频谱效率：

$$
R_{sum}=\sum_{k=1}^{K}\log_2(1+\mathrm{SINR}_k)
$$

单位是 `bps/Hz`。

代码上下文：

```python
p = np.abs(h @ w) ** 2
signal = np.diag(p)
interference = p.sum(1) - np.diag(p)
sum_rate = np.log2(
    1 + p_stream_w * signal /
    (p_stream_w * interference + noise_w)
).sum()
```

它表征最终用户/码字组合在原始浮点信道下的理论通信性能。

### 本代码中的重要限制

RRAM输出只用于决定 `users/codes`，随后CPU从理想量化码本重新构造并归一化 `w`：

```python
w = (Fr[:, codes] + 1j * Fi[:, codes]) * Scb
w /= np.linalg.norm(w, axis=0, keepdims=True)
sum_rate = calc_sum_rate(H[users], w, noise_w, p_stream_w)
```

所以RRAM模拟幅值没有直接进入sum-rate，只通过“选了谁、选了什么码字”间接影响结果。

`it=14`的sum-rate高于CPU，不表示RRAM MAC更准确，只表示它选择的另一组用户/码字在这一个随机信道样本上恰好得到更高的浮点性能。

## Q7：用户集合一致率与配对一致率是什么？

### 用户集合一致率

忽略顺序，比较RRAM与CPU选择的8名用户有多少相同：

$$
\eta_U=\frac{|U_{CPU}\cap U_{RRAM}|}{8}
$$

### 用户—码字配对一致率

比较 `(user, code)` 是否完全相同：

$$
\eta_{pair}=\frac{|P_{CPU}\cap P_{RRAM}|}{8}
$$

本次结果：

```text
             用户集合一致率    用户—码字配对一致率
it=10             62.5%              37.5%
it=14             50.0%              12.5%
```

物理意义：模拟MVM误差已经明显传播到算法决策层。

## Q8：`seg_h=None / col_w=None`表示什么？

它表示一次调用使用完整128×128阵列窗口：

```text
seg_h=None → 128行一起参与一次模拟累加
col_w=None → 同时计算128列
```

### `seg_h`的物理意义

`seg_h`控制每次有多少行参与同一列的模拟电流累加：

- `seg_h=128`：一次完成，速度快，但列电流最大；
- `seg_h=64`：分2段，CPU把两个结果相加；
- `seg_h=32`：分4段，CPU把四个结果相加。

减小 `seg_h`可以降低单次列电流、IR-drop、非线性和ADC饱和风险，但会增加ADC转换次数、偏置与噪声累加。

### `col_w`的物理意义

`col_w`控制同时工作的列数：

- 影响阵列总电流、同时转换规模和列间串扰；
- 不直接减少单列的128项点积幅度；
- 防止单列ADC饱和应优先调整 `seg_h`。

## Q9：本次整窗是否超过ADC量程？

目前不能确认。

日志中的：

```text
it10：约 -1013～674
it14：约 -1016～880
```

是SDK完成位展开、ADC采集和数字累加后的 `int32` 输出范围，不是原始ADC码。内部某些转换即使饱和，最终数字重组仍可能显示为上述范围。

因此当前严谨表述是：

> 本次采用128×128整窗；脚本没有保存原始ADC码，ADC是否饱和尚未验证。

验证时应保持权重和其他参数不变，只比较：

```text
seg_h=128, col_w=128
seg_h=64,  col_w=128
seg_h=32,  col_w=128
```

需要记录原始ADC上下限命中率、相关性、增益、校准前后NRMSE和决策一致率。

## Q10：指标之间的正确使用顺序

```mermaid
flowchart LR
  A[权重写入] --> B[写后逐点读回准确率/稳定率]
  B --> C[原始ADC饱和与稳定性]
  C --> D[四项实MVM误差]
  D --> E[mac_r/mac_i相关性、增益、NRMSE]
  E --> F[power误差]
  F --> G[用户/码字一致率]
  G --> H[SLNR与sum-rate]
```

不能跳过前面的物理和数值检查，只根据最后的sum-rate判断RRAM乘加正确。
