# BF-RRAM-python

> 跨项目协同：[[../跨项目协同_数字FPGA与HE100_RRAM]]。数字FPGA的48 bit功率、8用户泄漏、swap和并列规则作为本项目CPU后处理的算法标准。

HE-100 忆阻器波束赋形实验工作区（Cursor 与 Codex 共用）。

## 入门导读

- [[波束赋形代码科普_从128天线到RRAM计算]]：从无线通信物理意义、矩阵维度、端点差分，到两阶段 RRAM 计算和 Sum-rate 口径，按当前板上代码完整串讲。
- [[两阶段RRAM波束赋形_函数参数与代码导航]]：按真实代码列出关键函数签名、参数、矩阵形状、物理意义、调用关系和当前代码陷阱。

| 路径 | 用途 |
|------|------|
| `scripts/BF_Memristor_RRAM.py` | 上板脚本（写 int4 码本、`calculate`、SLNR）。默认 `chip_id=1`。 |
| `experiments/` | **所有上板记录**：日志、npy/csv/png、it_time、读回权重、对照说明。一次实验一个子目录。 |
| `RRAM模拟计算误差_实验设计.md` | 当前主线：只优化权重、ADC读出和calculate输入，使RRAM MVM接近CPU整数金标。 |
| `cim_char_12panel/` | 论文用 12 子图 CIM 特性：写一次 + 读出窗 + 模拟点积。默认 dry-run。 |

器件实验不要写进 `BF-FPGA-digital`。FPGA OOC 与阵列 MVM 不是同一条物理路径。

对照时一次只动一个量（写权重 / 读回 / MVM / `it_time` / `expand_mode`）。
