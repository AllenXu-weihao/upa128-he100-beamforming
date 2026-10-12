# 12 子图 CIM 特性（写一次，其余只读）

随机三值端点，**不是码本、不是用户、不是 Fr/Fi**。`seg_h` 不进图、不扫；SDK 内部行切分冻成 `ROW_CHUNK=8`。

## 次数

| 动作 | 次数 |
|------|------|
| `set_weight_int4` | **1**（64×32，`prog_cycle=480`） |
| `get_weight_int4` | **4** |
| `calculate` | **102**（it_time 8 + ADC 4 + 幅度 10 + 点积 80） |
| 会话 | **1** |

```text
python cim_char_12panel/run_campaign.py
python cim_char_12panel/run_campaign.py --execute
python cim_char_12panel/plot_12panel.py --from-campaign <OUTPUT_DIR>
```

## 12 格

**Fig.1 编程** 目标权重 / 读回权重（同一色标） / 端点编码 / L−R 直方图（窗名 W0–W3）  
**Fig.2 读出** `it_time` / 轨端 vs `it_time` / ADC 直方图 / 输入幅度  
**Fig.3 点积** 散点 / 残差 / 误差图（输入向量 × 列对） / 单向 vs 正负平均  

金标：`X @ 随机三值目标`。

## 档案出图

磁盘上旧目录仍叫 `Fr0`，图上改叫 **W0–W3**。不用 H@F、用户、码字。Fig.2 的 `it_time`/ADC/幅度曲线档案里没有，要跑 phase B。
