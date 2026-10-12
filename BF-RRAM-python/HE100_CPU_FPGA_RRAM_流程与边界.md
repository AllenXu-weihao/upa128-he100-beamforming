# HE-100 波束赋形：CPU、FPGA、RRAM 流程与边界

> 核对对象：板上 `/root/He-100_Demo/Simple_MVM/boshushuxing/BF_Memristor.py`、`He100_sdk/sdk_array_newsystem.py`、`He100_sdk/base_api.py`。  
> 核对日期：2026-09-11；板卡：`root@192.168.2.66`，Linux/PYNQ，FPGA manager 状态 `operating`。

## 一句话结论

当前 HE-100 实验不是“整个波束赋形算法都在 FPGA/RRAM”。它是异构流程：

- **ARM CPU（Python/NumPy）**：生成信道和 DFT 码本、量化、发起四次实数 MVM、组合复数结果、计算功率与 SLNR、执行贪心分配和 `swap_pass=1`、统计和画图。
- **FPGA PL + 底层驱动**：作为 RRAM 控制器和数据通路，完成片选、地址/时序控制、寄存器与 BRAM 数据搬运、读写脉冲、DAC/ADC 接口及阵列计算调用。
- **RRAM 阵列**：保存 int4 电导权重并完成输入电压与电导的模拟点积；输出经 ADC 数字化。

## 总流程图

> 大图独立浏览版：[`HE100_CPU_FPGA_RRAM_总流程图.html`](HE100_CPU_FPGA_RRAM_总流程图.html)  
> 建议在 Obsidian 中点击链接后用浏览器打开；页面可缩放、横向滚动，并包含 CPU、FPGA、RRAM 的分区说明。

```mermaid
flowchart TB
  subgraph CPU[ARM CPU / Python NumPy]
    C0[生成 UMi 信道 H<br/>生成 DFT 码本 F]
    C1[量化<br/>H → Hr, Hi<br/>F → Fr, Fi]
    C2[调用 SDK 写 Fr、Fi]
    C3[依次发起 4 次实数 MVM]
    C4[复数重组<br/>mac_r = HrFr - HiFi<br/>mac_i = HrFi + HiFr]
    C5[power = mac_r² + mac_i²]
    C6[计算 noise_int 与 Q16 SLNR]
    C7[初选 8 用户 + assign_codes<br/>+ swap_pass=1]
    C8[计算功率、sum-rate<br/>保存 NPY/CSV/PNG]
  end

  subgraph FPGA[FPGA PL + libBaseApi 驱动]
    P0[MMIO 寄存器 / BRAM<br/>片选、地址和操作码]
    P1[生成写权重的<br/>SET/RESET/FORM 控制时序]
    P2[配置积分时间、WL 时序<br/>组织输入 data_type / expand_mode]
    P3[驱动 DAC/WL/BL/SL<br/>采集并返回 ADC 数据]
  end

  subgraph RRAM[HE-100 RRAM 阵列]
    R0[Fr int4 电导区<br/>行 0..Nt-1]
    R1[Fi int4 电导区<br/>行 Nt..2Nt-1]
    R2[模拟矩阵向量乘<br/>电压 × 电导 → 列电流]
  end

  C0 --> C1 --> C2 --> P0 --> P1
  P1 --> R0
  P1 --> R1
  C2 --> C3 --> P0 --> P2 --> R2 --> P3 --> C4
  R0 --> R2
  R1 --> R2
  C4 --> C5 --> C6 --> C7 --> C8
```

## 一次复数 `H × F` 的实际调用

```mermaid
sequenceDiagram
  participant CPU as ARM CPU / BF_Memristor.py
  participant SDK as SDK + libBaseApi.so
  participant FPGA as FPGA PL 控制器
  participant RRAM as RRAM + ADC

  CPU->>SDK: set_weight_int4(Fr, [0,0,Nt,Nc])
  SDK->>FPGA: MMIO/驱动：片选、地址、prog_cycle=40
  FPGA->>RRAM: SET/RESET/校验，写入 Fr 电导
  CPU->>SDK: set_weight_int4(Fi, [Nt,0,Nt,Nc])
  SDK->>FPGA: MMIO/驱动：片选、地址、写脉冲
  FPGA->>RRAM: 写入 Fi 电导

  CPU->>SDK: calculate(Hr, Fr)
  SDK->>FPGA: 输入、地址、int8、expand_mode=1
  FPGA->>RRAM: 施加输入并启动积分
  RRAM-->>FPGA: 列电流 → ADC
  FPGA-->>SDK: int32 YrFr

  CPU->>SDK: calculate(Hi, Fi)
  SDK-->>CPU: int32 YiFi
  CPU->>SDK: calculate(Hr, Fi)
  SDK-->>CPU: int32 YrFi
  CPU->>SDK: calculate(Hi, Fr)
  SDK-->>CPU: int32 YiFr

  CPU->>CPU: mac_r=YrFr-YiFi
  CPU->>CPU: mac_i=YrFi+YiFr
  CPU->>CPU: |HF|²、SLNR、码字分配、swap
```

## 功能边界

### ARM CPU 确定执行

对应 `BF_Memristor.py`：

1. `umi_sc_channel()`：UMi 信道、路径损耗和随机多径。
2. `steering()`：生成 DFT/阵列码本。
3. `quantize_complex()`：H 和 F 的定点量化及缩放因子。
4. `calculate_tiled()`：决定阵列切片顺序，多块返回值在 NumPy 中相加。
5. `mvm_hf()`：发起四次实 MVM，并在 CPU 上做复数加减组合。
6. `power_int = mac_r ** 2 + mac_i ** 2`：功率平方。
7. `slnr_metric_q()`：Q16 SLNR 整数除法。
8. `assign_codes()`：α 屏蔽、互斥码字贪心分配。
9. `slnr_swap_select()`：初选用户和 `swap_pass=1` 交换搜索。
10. `calc_sum_rate()`、结果打印、NPY/CSV/PNG 保存和热力图。

因此，**当前板上 FPGA 没有执行数字 FPGA 工程中的 S1/S2/S3 波束赋形 RTL**；尤其 SLNR、交换选择仍在 ARM Python。

### FPGA PL 确定执行

底层 `base_api.py` 使用：

- `MMIO(0xA0000000, 0x4000)`：控制/状态寄存器；
- `MMIO(0xB0010000, 0x1000)`：片上 BRAM 窗口；
- `OP_CALC / OP_SET / OP_RESET / OP_READ / OP_SELECT_CHIP`：阵列操作；
- `cfgReadPulse()`：积分时间和 WL 前后时序；
- 芯片选择、行列地址、读写/计算启动与完成；
- RRAM 外围 DAC、ADC、WL/BL/SL 控制和返回数据搬运。

`SDKArray(chip_id=1)` 选择第二块 RRAM；`it_time=10/14` 是硬件积分时间，不是 CPU 重复累加次数。

### RRAM 确定执行

1. 用 2T2R/差分电导状态保存 `[-8,7]` 的 int4 权重。
2. `Fr` 和 `Fi` 占用两个阵列窗口。
3. 接收行输入电压，在选定行列窗口内产生并行列电流，即模拟 MVM 核心。
4. 输出由外围 ADC 采样后返回数字结果。

RRAM **不执行**复数减加、平方、除法、SLNR、用户排序或 swap；这些都在 CPU。

## 不能过度断言的边界

`elemem_calc_array()` 最终进入闭源 `libBaseApi.so` 的 `ElememDev_CalcArray()`。Python 能证明 FPGA 负责 MMIO/BRAM 和阵列控制，也能证明最终返回 `int32`；但仅凭现有源码，无法把 `expand_mode=1` 的每一步位展开、符号处理、移位累加精确拆分为“全部在 PL”或“部分在 ARM/C 驱动”。严谨标注应为：

> **FPGA PL 与底层 C 驱动协同完成输入展开、阵列读出及数字结果整理；RRAM承担其中的模拟点积。**

## 与数字 FPGA 方案的区别

```mermaid
flowchart LR
  A[当前 HE-100 板卡实验] --> A1[CPU：量化与算法调度]
  A --> A2[FPGA：RRAM 控制/数据搬运]
  A --> A3[RRAM：实数 MVM]
  A --> A4[CPU：复数组合、功率、SLNR、swap]

  B[VU13P 数字 FPGA 目标] --> B1[S1：复数 HF MAC]
  B --> B2[S2：功率、SLNR、用户/码字、swap]
  B --> B3[S3：Fs × x]
```

两者的算法金标可以相同，但硬件分工不同：HE-100 目前只把实数 MVM 下沉到 RRAM/FPGA 控制通路；VU13P 目标是把完整 S1、S2、S3 都放入数字 FPGA。
