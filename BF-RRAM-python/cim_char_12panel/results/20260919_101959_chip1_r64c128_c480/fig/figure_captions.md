# 图注与论文写法（64x64 pair 实测）

阵列：chip_id=1，地址 [0,0,64,128]，即 **64 行 x 64 个差分对**（128 列物理 int4 胞，共 8192 个器件）。只写一次，prog_cycle=480，ROW_CHUNK=8 锁死。随机三值端点编码，不是波束码本。

## 图 1  Programming

**物理意义。** 每个逻辑权重 q 属于 {+1, 0, -1}，用一对 int4 胞 (L,R) 差分表示：+1 -> [7,-8]，0 -> [-8,-8]，-1 -> [-8,7]，连续值 q=(L-R)/15。图 1a 是写入目标（64x64 pair 热力图），图 1b 是写完后三次读回的中位数，图 1a-b 是二者之差（完全一致为白；1 档偏差里只标出偏离端点更远的约 40%，避免铺满），图 1c 是 (L,R) 二维占据，图 1d 是写前/写后 L-R 直方图。

**作用。** 图 1 回答“权重有没有住进器件”。逻辑正确率看三值台阶对不对；连续 NRMSE 看 (L-R)/15 离目标多远；白底差值图排除成片坏区；occupancy 看是不是三个端点而不是中间模拟态；直方图看写脉冲是否把原来散开的电导差收拢到 -15/0/+15。

**论文中可写。** We program a 64x64-pair tile with endpoint-differential int4 codes. Target and readback maps agree at the ternary level (logical accuracy 100.00%, continuous NRMSE 1.67%). Exact matches are white. To keep the difference map readable we plot the ~40% of 1-code pair misses that sit farthest from the designed endpoints (plus any >=2-LSB error). The (L,R) occupancy concentrates on the three designed endpoints, and the L-R histogram collapses onto {-15, 0, +15} after programming.

本次实测：logical=1.0000，连续 NRMSE=0.0167（1.67%）。

## 图 2  Pearson r versus it_time

**物理意义。** it_time 是 ADC 对列电流的积分时间。积分越长，有用电荷越多、SNR 越高，但列电流大时也会开始撞 ADC 满量程。纵轴是校准后乘加与 CPU 金标 Y=Xq 的 Pearson 相关系数。仿射校准 Y=a*y+b 只要 a>0 就不改变 r，所以这条曲线看的是“排不排序”，不是绝对幅度。

**作用。** 用来选读出工作点。旧的幅度/轨端/NRMSE 窗图不再使用：r 随 it_time 上升并饱和，说明积分从“电荷不够”走到“已经够用”。本实验 it=2/4/6/8 的 r 为 it=2 r=0.7668, it=4 r=0.8631, it=6 r=0.8983, it=8 r=0.8984。注意：图 2 扫积分是单向读出（与写入后直接 calculate 同一协议），所以饱和在 r~0.90；图 3 才用双极性对消窗偏置，r 会更高。6 与 8 几乎重合，工作点 it_time=8 落在饱和区而不是过积分区。

**论文中可写。** Holding the programmed weights fixed, we sweep the ADC integration time and evaluate Pearson r between the CPU integer gold Y=Xq and the gain-calibrated RRAM MVM on held-out inputs. r increases from 0.77 at it_time=2 to 0.90 at it_time=6-8 and then saturates; the operating point it_time=8 is chosen on this plateau.

本次实测：it=2 r=0.7668, it=4 r=0.8631, it=6 r=0.8983, it=8 r=0.8984

## 图 3  Antipodal analog MVM

**物理意义。** 在工作点 it_time=8 上做模拟矩阵向量乘。金标是 CPU 上 X @ 目标三值（不是读回权重）。板子输出做一次全局增益/偏置校准。双极性读出 [Y(x)-Y(-x)]/2 对消每段 8 行 ADC 窗的加性偏置。图 3a 用小点散点（不用 hexbin，避免格子看起来像巨大的点）；图 3b 是双极性残差直方图；图 3c 是残差空间图（行=输入向量，列=pair）；图 3d 只保留双极性绿点，不再画单极性。

**作用。** 图 1 说明写入对了，图 3 说明乘加直不直。散点贴 1:1 线、残差以 0 为中心、没有成列的系统色带，才说明 CIM 乘法可用。64x64 pair 只有 8 段累加，比整片 72 段轻，所以误差比全芯片小。

**论文中可写。** We report analog MVM on the 64x64-pair tile using antipodal averaging [Y(x)-Y(-x)]/2. After a global affine calibration fitted on a training set, held-out predictions track the integer gold with Pearson r=0.979 and NRMSE=20.3%. Residual maps show no structured programming failure; remaining error is analog accumulation across ROW_CHUNK=8 segments.

本次实测：antipodal NRMSE=0.2030（20.3%），r=0.9792。
