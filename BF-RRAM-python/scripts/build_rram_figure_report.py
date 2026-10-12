from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle


ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "IM_BF_fig"
OUT_DIR = ROOT / "output" / "pdf"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_PDF = OUT_DIR / "RRAM_IM_BF_逐图学术解读_20260916.pdf"

FONT_PATH = Path(r"C:\Windows\Fonts\msyh.ttc")
if not FONT_PATH.exists():
    FONT_PATH = Path(r"C:\Windows\Fonts\simsun.ttc")
pdfmetrics.registerFont(TTFont("CN", str(FONT_PATH), subfontIndex=0))

PAGE_W, PAGE_H = A4
BLUE = colors.HexColor("#0072B2")
GREEN = colors.HexColor("#009E73")
ORANGE = colors.HexColor("#E69F00")
RED = colors.HexColor("#D55E00")
PURPLE = colors.HexColor("#CC79A7")
DARK = colors.HexColor("#202124")
GRAY = colors.HexColor("#667085")
LIGHT = colors.HexColor("#E5E7EB")
PALE = colors.HexColor("#F6F7F9")

STYLE = ParagraphStyle(
    "body", fontName="CN", fontSize=8.5, leading=12.0,
    textColor=DARK, alignment=TA_LEFT, wordWrap="CJK",
)
STYLE_SMALL = ParagraphStyle(
    "small", parent=STYLE, fontSize=7.6, leading=10.5, textColor=GRAY,
)
STYLE_CENTER = ParagraphStyle(
    "center", parent=STYLE, alignment=TA_CENTER,
)
STYLE_LABEL = ParagraphStyle(
    "label", parent=STYLE, fontSize=8.1, leading=11, textColor=colors.white,
    alignment=TA_CENTER,
)
STYLE_HEAD = ParagraphStyle(
    "head", parent=STYLE, fontSize=12, leading=16, textColor=DARK,
)


FIGURES = [
    {
        "file": "01_scenario_and_two_stage_rram_chain.png",
        "title": "图 1  无线场景与两阶段 RRAM 波束赋形链路",
        "type": "场景示意 + 实验元数据 + 实际配对结果",
        "source": "00_conditions/metadata.json、UPA128.m 中固定的 16 个用户坐标、summary.json 中 CPU/RRAM 用户选择结果。",
        "read": "左侧是 16 用户和 16 x 8 UPA 场景。绿色表示 CPU 与 RRAM 都选中，橙色和红色表示二者独有用户。右侧把 H * F 查询、SLNR 选择、F_sel * S 真实预编码和速率分析连成一条硬件链。",
        "insight": "本工作的核心不是一次孤立 MVM，而是两个用途不同的 RRAM MVM：第一阶段估计用户对全部候选波束的响应，第二阶段用选出的 8 个波束真正合成 128 天线发射样本。保存的目标、读回、原始 MVM、配对和速率构成逐级可追溯证据。",
        "claim": "可写入论文：在同一 HE-100 实验流程中完成了码本查询和多流预编码两个 CIM 阶段，并把器件级权重、矩阵级误差与系统级频谱效率贯通。",
        "boundary": "场景几何依据代码中的固定坐标绘制，RRAM 方框也是功能示意，不是板卡实拍或芯片显微图。主文仍应补一张真实板卡照片。",
        "placement": "主文 Fig. 1。作为整篇论文的入口，建议与板卡照片、SDK/FPGA 数据路径组合成多面板总览。",
    },
    {
        "file": "02_rram_physical_mapping_and_differential_cell.png",
        "title": "图 2  端点差分编码与 RRAM 物理地址映射",
        "type": "地址和控制参数为实测记录；单元图为物理逻辑示意",
        "source": "00_conditions/metadata.json 中 chip_id、Fr0/Fi0/Fr1/Fi1、Wr0/Wi0/Wr1/Wi1 地址及编程参数。",
        "read": "一个逻辑三值权重使用相邻两个物理列。左减右得到 +15、0 或 -15，分别表示 +1、0、-1。蓝色 4 个 128 x 128 区域存码本，绿色 4 个 8 x 128 区域存选中预编码矩阵。",
        "insight": "算法权重不是直接等同于某一个忆阻器状态，而是由两列电导响应的差表示。分类阈值可判断逻辑符号，但真实模拟乘加使用连续差值 d / 15，因此端点的小偏差仍会积累为列电流误差。",
        "claim": "可写入论文：采用端点差分编码增强三值权重的符号裕量，并在 chip_id=1 的八个明确物理窗口中分别部署第一阶段码本和第二阶段预编码矩阵。",
        "boundary": "图中的 7 和 -8 是 SDK 读回状态码，不应直接标成电压、电导或物理电阻值。若论文需要器件量纲，必须由板卡标定关系换算。",
        "placement": "主文 Fig. 2a-b 或 Extended Data。与真实阵列/板卡照片并列最有说服力。",
    },
    {
        "file": "03_codebook_and_selected_beams.png",
        "title": "图 3  128 码字三值码本及 16 x 8 阵面权重",
        "type": "算法设定值；用于说明写入 RRAM 的物理对象",
        "source": "01_codebook/codebook_ternary_real.csv、codebook_ternary_imag.csv，以及本次 RRAM 选择出的码字索引。",
        "read": "上方两张 128 x 128 热图分别是所有码字的实部和虚部三值权重。下方把一个被选码字恢复为 8 行垂直、16 列水平的阵面图。",
        "insight": "一个码字代表一束完整波束，包含 128 根天线的复数权重，不是数据比特，也不是某一根天线。实部和虚部共同决定各天线的幅度与相位关系。",
        "claim": "可写入论文：所部署的码本在 16 x 8 UPA 上形成 128 个候选二维空间波束，RRAM 第一阶段并行评价用户与这些波束的匹配程度。",
        "boundary": "这是目标码本，不是写后读回结果；写入真实性应由图 4-6 支撑。单个阵面权重图也不等同于 OTA 实测方向图。",
        "placement": "主文 Fig. 1 的算法面板，或 Extended Data 中解释码字物理意义。",
    },
    {
        "file": "04_query_weight_write_readback.png",
        "title": "图 4  第一阶段四区域码本权重写入与读回",
        "type": "RRAM 实测写后读回",
        "source": "04_query_program/Fr0、Fi0、Fr1、Fi1 中 final_target_ternary、final_continuous_weight 和差值文件。",
        "read": "每一行对应一个物理区域；三列依次为目标三值权重、由相邻列读回差值换算的连续权重，以及实际减目标的连续误差。",
        "insight": "四个区域整体保留目标纹理，误差主要表现为不改变符号的小幅连续扰动。这解释了为何逻辑正确率接近 100%，而后续 H * F 仍存在明显模拟误差。",
        "claim": "可写入论文：完整 128 码字复数码本被分配到四个 128 x 128 物理窗口，并通过三次读回中位数验证其连续差分权重。",
        "boundary": "这是一轮重新编程后的空间误差图，不能替代多轮重新写入、跨时间、跨温度或跨芯片的统计。",
        "placement": "主文 Fig. 2c-e；完整四区域图可放 Extended Data。",
    },
    {
        "file": "05_precoder_weight_write_readback.png",
        "title": "图 5  第二阶段四区域预编码权重写入与读回",
        "type": "RRAM 实测写后读回",
        "source": "06_precoder_program/Wr0、Wi0、Wr1、Wi1 中目标、三次读回、连续权重和误差。",
        "read": "8 个已选码字构成 128 x 8 复预编码矩阵。其前后两组码字的实部、虚部分别写入 Wr0、Wi0、Wr1、Wi1。图中比较目标、实际和连续误差。",
        "insight": "第二阶段只占用每个区域 8 个物理行，但承担真实 F_sel * S 计算。它把第一阶段输出的离散配对变成了实际天线域样本，因此是端到端链路中不可省略的一次模拟误差来源。",
        "claim": "可写入论文：选择出的 8 束波束被重新映射到独立 RRAM 窗口，并完成写后读回验证后用于多流预编码。",
        "boundary": "由于只使用 8 行，该结果不代表完整 128 行阵列在相同条件下的最坏写入波动；需要跨地址窗口复现实验。",
        "placement": "Extended Data 或主文第二阶段硬件面板。",
    },
    {
        "file": "06_weight_programming_metrics.png",
        "title": "图 6  八区域权重写入误差的分层评价",
        "type": "RRAM 实测统计",
        "source": "summary.json 中 query_weight_program 和 precoder_weight_program 的 final_audit。",
        "read": "左图为连续差分权重 NRMSE；右图并列物理端点精确失配率和三值逻辑失效率。下方解释两种指标为何不能混用。",
        "insight": "物理 cell 精确失配约为 1.8%-3.4%，但三值逻辑失效率约为 0%-0.024%，连续权重 NRMSE 为 1.41%-2.10%。差分端点提供了很强的符号容错，却没有消除模拟幅值误差。",
        "claim": "可写入论文：端点差分编码将物理状态偏差转化为较小的连续权重扰动，并在八个部署区域保持近乎无错的三值判决。",
        "boundary": "不能仅凭逻辑正确率宣称模拟权重无误差。对 MVM 精度最相关的仍是连续 NRMSE 和误差空间相关性。",
        "placement": "主文权重精度面板或 Extended Data 的核心定量图。",
    },
    {
        "file": "07_query_mvm_fidelity.png",
        "title": "图 7  第一阶段 H * F 的模拟计算保真度",
        "type": "RRAM 实测 MVM 与数字参考对比",
        "source": "03_digital/mac_real|imag.csv、05_query_mvm/rram_query_complex_real|imag.csv 和 query_metrics.json。",
        "read": "实部、虚部散点越接近对角线越好；右侧热图分别显示 RRAM 响应幅度和绝对复误差；下方给出全部 2048 个复输出的误差分布。",
        "insight": "复相关性 0.98786 表明响应矩阵总体形状保持较好，但复 NRMSE 0.15545 说明绝对数值仍有不可忽略的增益和残差。误差热图存在用户相关结构，提示误差并非完全独立白噪声。",
        "claim": "可写入论文：RRAM 保留了用于用户-波束选择的 H * F 响应结构，为任务级选择鲁棒性提供基础。",
        "boundary": "相关性高不等价于数值精确；必须与 NRMSE、增益偏差、最大误差和最终选择结果一起报告。",
        "placement": "主文 Fig. 3。散点、误差图和任务结果应保持同一数据版本。",
    },
    {
        "file": "08_region_calibration_validation.png",
        "title": "图 8  八个 RRAM 区域的独立校准验证",
        "type": "RRAM 实测校准；独立验证集",
        "source": "05_query_mvm/calibration 与 07_precoding/calibration 中 validation_ideal、validation_estimate，以及 summary.json 校准指标。",
        "read": "上排是查询码本四区，下排是预编码四区。横轴为理想输出，纵轴为校准后估计，虚线是理想一致线。",
        "insight": "各区域在未参与拟合的验证样本上仍紧贴对角线，说明区域特定斜率和截距能补偿主要固定增益/偏置。不同区域的 NRMSE 仍有差别，支持按物理区域分别标定。",
        "claim": "可写入论文：采用独立训练/验证数据的分区校准降低系统性模拟读出偏差，而不是用最终任务数据反向拟合。",
        "boundary": "现有验证属于同一实验时段；尚未证明校准跨重写、跨温度和长时间漂移仍稳定。",
        "placement": "Extended Data。主文只保留一张代表性校准图和校准前后消融。",
    },
    {
        "file": "09_user_codeword_selection.png",
        "title": "图 9  用户-码字选择及其任务级影响",
        "type": "RRAM 实测响应 + CPU 后处理选择",
        "source": "03_digital/beam_power_q14.csv、05_query_mvm/rram_beam_power_q14.csv、数字与 RRAM 选择索引和速率文件。",
        "read": "上方比较 CPU 与 RRAM 的 16 x 128 响应功率图，并标出选中点；下方逐对比较用户-码字组合及选择阶段速率。",
        "insight": "8 对中有 7 对完全重合。即使存在 1 对差异，RRAM 配对在 CPU 理想后续计算下仍达到 32.209 bit/s/Hz，相对数字参考 32.953 的选择损失约为 2.26%。任务性能比索引逐项一致更有意义。",
        "claim": "可写入论文：模拟 H * F 误差只引起有限的配对变化，用户选择和波束分配在频谱效率指标上具有较强鲁棒性。",
        "boundary": "这一步的速率仍使用 CPU 理想预编码，只隔离第一阶段选择误差，不能称为完整 RRAM 端到端速率。",
        "placement": "主文 Fig. 4。建议增加发生交换位置的第一/第二候选判决裕量。",
    },
    {
        "file": "10_precoder_fidelity.png",
        "title": "图 10  第二阶段实测有效预编码矩阵",
        "type": "RRAM 实测 F_sel * S，经全秩导频系统辨识",
        "source": "07_precoding/amp_32_trial_01 中 target_total_power、effective_total_power 和 trial_result.json。",
        "read": "比较目标预编码矩阵、由 Hadamard 导频恢复的有效预编码矩阵和二者差值。所有矩阵统一归一化到 Frobenius 功率 8。",
        "insight": "幅度 32、trial 1 下复 NRMSE 约 0.1449、相关性约 0.9896。高相关性说明空间结构保持，但每根天线、每条流上的残差会改变有效信道的对角项和串扰项。",
        "claim": "可写入论文：第二阶段不是由码字索引直接推算速率，而是通过真实 RRAM F_sel * S 输出辨识有效预编码器，再进入通信性能计算。",
        "boundary": "有效矩阵来自系统辨识，并非直接逐 cell 电导读回；导频、校准和归一化方式必须在 Methods 中完整说明。",
        "placement": "主文 Fig. 5 或 Extended Data。它是证明真实预编码计算发生在 RRAM 上的关键图。",
    },
    {
        "file": "11_radiation_pattern_target_vs_rram.png",
        "title": "图 11  模拟误差的无线空间意义：目标与 RRAM 波束图",
        "type": "由 RRAM 实测有效预编码矩阵推导的阵列远场",
        "source": "amp_32_trial_01 的 target_total_power 和 effective_total_power；采用 UPA128.m 的 16 x 8、水平索引优先、半波长间距模型。",
        "read": "前两幅是 8 束波束合成功率的目标和 RRAM 结果，第三幅是 dB 差值。统计只在目标方向图高于 -15 dB 的有效区域计算。",
        "insight": "在有效波束区域内，中位绝对方向图误差约 0.25 dB，95 分位约 0.67 dB。矩阵 NRMSE 看似较大，但在空间合成域中主波束结构保持较好，说明误差受到阵列求和和功率归一化部分平均。",
        "claim": "可写入论文：实测模拟预编码误差在目标 UPA 模型下仅造成有限的空间功率扰动，为最终 Sum-rate 保持提供物理解释。",
        "boundary": "这是基于理想阵元和远场模型的计算图，不是暗室或 OTA 直接测量；不能写成 measured radiation pattern。",
        "placement": "主文强推荐。标题应使用 inferred 或 reconstructed radiation pattern，避免误解。",
    },
    {
        "file": "12_input_readout_operating_point.png",
        "title": "图 12  输入幅度与 RRAM 读出工作点",
        "type": "RRAM 实测输入扫描；SDK 累计原始返回量",
        "source": "07_precoding 各幅度 trial_01 的 raw_ranges.json，以及 summary.json 的预编码 NRMSE 和 Sum-rate。",
        "read": "左图显示 8 路实/虚、前/后半区原始返回最大绝对值随输入幅度变化；右侧分别显示预编码 NRMSE 和 Sum-rate。",
        "insight": "原始返回范围随输入近似线性增加。最小预编码 NRMSE 出现在幅度 48，而最高 Sum-rate 出现在幅度 32，说明局部矩阵误差最小并不必然等于最终无线任务最优，输入应按任务指标选择。",
        "claim": "可写入论文：通过输入幅度扫描确定模拟读出与系统性能之间的折中工作点，幅度 32 在本次样本上给出最高端到端频谱效率。",
        "boundary": "raw_ranges 是 SDK 经多次低位宽转换和数字累加后的返回范围，不是单次 4-bit ADC 码。没有 per-conversion rail-hit 计数时不能证明 ADC 从未饱和。",
        "placement": "Extended Data。后续补 ADC rail-hit、分段数和位展开消融后可进入主文。",
    },
    {
        "file": "13_effective_channel_and_stream_rates.png",
        "title": "图 13  有效多用户信道和逐流频谱效率",
        "type": "实测有效预编码矩阵进入固定信道模型后的系统指标",
        "source": "08_rate 中 digital_matlab_equivalent、rram_selection_cpu_ideal、amp_32_trial_03 的 effective_channel 和 per_stream 文件。",
        "read": "三张 8 x 8 热图比较数字参考、RRAM 配对加 CPU 理想预编码和完整 RRAM。下方逐流柱图分解每条数据流的速率。",
        "insight": "三种结果都保持以对角项为主的有效信道，但 RRAM 误差对各流影响不均匀。部分弱流的相对退化明显，却会被其他高 SINR 流的高数值部分补偿，因此只给总 Sum-rate 会隐藏结构性问题。",
        "claim": "可写入论文：完整 RRAM 预编码保留了多用户有效信道的主要对角结构，并在逐流层面揭示模拟误差造成的信号与干扰重分配。",
        "boundary": "速率基于固定信道模型和实测 F_eff 计算，不是空口接收机直接测得的吞吐率或 BER。",
        "placement": "主文 Fig. 6 的机理面板或 Extended Data。",
    },
    {
        "file": "14_sum_rate_end_to_end.png",
        "title": "图 14  端到端 Sum-rate 与损失分解",
        "type": "完整 RRAM 实验汇总",
        "source": "summary.json 及 08_rate 中数字参考、选择理想、matched CPU 和 15 次幅度/试次结果。",
        "read": "左图比较五种输入幅度下数字参考、matched CPU 和 RRAM 均值；误差条为同一已编程权重下 3 次预编码/读出标准差。右图分解幅度 32 的主要参考值。",
        "insight": "数字参考为 32.953 bit/s/Hz；RRAM 配对加 CPU 理想为 32.209；完整 RRAM 最佳均值为 31.455。相对数字参考总损失约 4.55%，其中选择阶段约 2.26%，第二阶段模拟预编码带来数量级相近的附加损失。",
        "claim": "可写入论文：两阶段实测 RRAM 链路在功率一致的比较条件下保留约 95.45% 的数字参考 Sum-rate。",
        "boundary": "数字参考是本算法和码本下的 MATLAB/CPU 基线，不应称为全局理论上界。3 次误差条也不包含重新编程波动。",
        "placement": "主文最终结果图。投稿前补 CPU selection + RRAM precoding，形成 CPU/RRAM 选择 x CPU/RRAM 预编码的 2 x 2 消融。",
    },
    {
        "file": "15_experiment_provenance.png",
        "title": "图 15  板上实验来源、控制参数与证据边界",
        "type": "机器可读实验记录",
        "source": "00_conditions/metadata.json、脚本和 MATLAB SHA-256、各阶段结果目录。",
        "read": "记录模式、chip_id、起止时间、编程周期、写后读回、MVM 参数、随机种子和代码哈希，并区分当前日志能支撑与不能支撑的论文主张。",
        "insight": "代码哈希、MATLAB 哈希、精确地址和原始数据层级使实验可追溯，也避免后续把不同代码版本或不同驻留权重混合比较。这是高可信系统论文的必要条件。",
        "claim": "可写入论文 Methods/Data availability：所有板上实验条件、权重读回、原始 MVM 和最终性能均以同一 run_id 和不可混淆的代码哈希归档。",
        "boundary": "日志只能证明软件记录的一致性，不能独立替代板卡照片、供电功耗、仪器时序或第三方复现。",
        "placement": "Extended Data 或 Supplementary Methods。",
    },
]


def draw_header_footer(c: canvas.Canvas, page_no: int, section: str):
    c.setStrokeColor(LIGHT)
    c.line(34, 28, PAGE_W - 34, 28)
    c.setFont("CN", 7.5)
    c.setFillColor(GRAY)
    c.drawString(36, 15, "HE-100 RRAM in-memory beamforming - figure interpretation")
    c.drawRightString(PAGE_W - 36, 15, f"{section}  |  {page_no}")


def paragraph(c, text, x, y_top, w, style=STYLE):
    p = Paragraph(text, style)
    _, h = p.wrap(w, PAGE_H)
    p.drawOn(c, x, y_top - h)
    return h


def draw_cover(c):
    c.setFillColor(DARK)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("CN", 25)
    c.drawString(48, 742, "RRAM 波束赋形实验")
    c.setFont("CN", 19)
    c.drawString(48, 704, "逐图学术解读、Insight 与论文结论")
    c.setFillColor(colors.HexColor("#B8C0CC"))
    c.setFont("CN", 10)
    c.drawString(48, 675, "基于 2026-09-15 HE-100 完整复现实验 | 2026-09-16")
    gallery = FIG_DIR / "00_gallery.png"
    c.drawImage(ImageReader(str(gallery)), 48, 225, width=499, height=400, preserveAspectRatio=True, anchor="c", mask="auto")
    c.setFillColor(colors.white)
    c.setFont("CN", 11)
    c.drawString(48, 160, "内容：15 张科学图 + 数据来源 + 读图方法 + 可支持结论 + 证据边界")
    c.setFillColor(colors.HexColor("#56B4E9"))
    c.rect(48, 118, 160, 5, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#009E73"))
    c.rect(208, 118, 160, 5, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#E69F00"))
    c.rect(368, 118, 179, 5, fill=1, stroke=0)
    c.showPage()


def draw_executive_summary(c, page_no):
    c.setFillColor(DARK)
    c.setFont("CN", 18)
    c.drawString(38, 802, "执行摘要：当前数据最强的论文叙事")
    paragraph(c, "本实验最有价值之处不是单个忆阻器状态或一次矩阵乘法，而是建立了从端点差分权重、第一阶段 H * F、用户-码字选择、第二阶段 F_sel * S 到最终 Sum-rate 的完整误差链。该链路允许把器件误差、模拟 MVM 误差和无线系统损失分开讨论。", 40, 765, 515, STYLE_HEAD)
    metrics = [
        ["连续权重 NRMSE", "1.41%-2.10%", BLUE],
        ["H * F 复相关性", "0.98786", GREEN],
        ["用户-码字重合", "7 / 8", ORANGE],
        ["完整 RRAM Sum-rate", "31.455 bit/s/Hz", PURPLE],
        ["相对数字参考损失", "4.55%", RED],
    ]
    y = 650
    for label, value, color in metrics:
        c.setFillColor(PALE)
        c.roundRect(48, y - 42, 499, 52, 8, fill=1, stroke=0)
        c.setFillColor(color)
        c.rect(48, y - 42, 7, 52, fill=1, stroke=0)
        c.setFillColor(DARK)
        c.setFont("CN", 10)
        c.drawString(72, y - 13, label)
        c.setFont("CN", 15)
        c.drawRightString(525, y - 16, value)
        y -= 70
    paragraph(c, "建议主文顺序：场景和两阶段链路 -> 差分权重与物理地址 -> H * F 精度 -> 用户-码字选择 -> 实测 F_sel * S 和重构波束 -> 有效信道与 Sum-rate。权重全图、校准、输入工作点和实验 provenance 放 Extended Data。", 48, 280, 499, STYLE_HEAD)
    paragraph(c, "审稿风险：目前只有同一批已编程权重下的三次运行重复性；还缺多次重新写权重统计、直接 ADC rail-hit 计数、板卡功耗/延迟和 OTA 波束或 BER。", 48, 165, 499, STYLE_HEAD)
    draw_header_footer(c, page_no, "summary")
    c.showPage()


def draw_figure_page(c, page_no, idx, fig):
    c.setFillColor(DARK)
    c.setFont("CN", 14)
    c.drawString(36, 808, fig["title"])
    c.setFillColor(BLUE)
    c.roundRect(36, 778, 523, 20, 5, fill=1, stroke=0)
    p = Paragraph(f"<font color='#FFFFFF'><b>证据类型：</b>{fig['type']}</font>", STYLE_SMALL)
    p.wrapOn(c, 505, 18)
    p.drawOn(c, 45, 782)
    img_path = FIG_DIR / fig["file"]
    img = ImageReader(str(img_path))
    iw, ih = img.getSize()
    max_w, max_h = 523, 310
    scale = min(max_w / iw, max_h / ih)
    dw, dh = iw * scale, ih * scale
    x = 36 + (523 - dw) / 2
    y = 455 + (310 - dh) / 2
    c.drawImage(img, x, y, width=dw, height=dh, preserveAspectRatio=True, mask="auto")
    c.setStrokeColor(LIGHT)
    c.rect(36, 455, 523, 310, fill=0, stroke=1)

    rows = [
        [Paragraph("数据来源", STYLE_LABEL), Paragraph(fig["source"], STYLE)],
        [Paragraph("如何读图", STYLE_LABEL), Paragraph(fig["read"], STYLE)],
        [Paragraph("Insight", STYLE_LABEL), Paragraph(fig["insight"], STYLE)],
        [Paragraph("论文结论", STYLE_LABEL), Paragraph(fig["claim"], STYLE)],
        [Paragraph("证据边界", STYLE_LABEL), Paragraph(fig["boundary"], STYLE)],
        [Paragraph("建议位置", STYLE_LABEL), Paragraph(fig["placement"], STYLE)],
    ]
    table = Table(rows, colWidths=[73, 450])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), BLUE),
        ("BACKGROUND", (1, 0), (1, -1), PALE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOX", (0, 0), (-1, -1), 0.5, LIGHT),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, LIGHT),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    tw, th = table.wrap(523, 410)
    table.drawOn(c, 36, 438 - th)
    draw_header_footer(c, page_no, f"figure {idx}")
    c.showPage()


def draw_synthesis(c, page_no):
    c.setFillColor(DARK)
    c.setFont("CN", 18)
    c.drawString(38, 802, "综合 Insight 与下一步实验优先级")
    sections = [
        ("1. 已形成的闭环", GREEN, "权重写入误差约 2% -> H * F NRMSE 约 15.5% -> 7/8 配对重合 -> 选择阶段约 2.26% 速率损失 -> 第二阶段 RRAM 预编码后总损失约 4.55%。这是当前最强的因果叙事。"),
        ("2. 最应突出忆阻器特性的图", BLUE, "图 2、4、5、6 展示差分权重和物理地址；图 7、8、10 展示模拟读出、区域校准和 MVM；图 11 把模拟矩阵误差转换成空间波束误差。三类图必须同时出现，才能证明不是纯 CPU 仿真。"),
        ("3. 立即可补的关键消融", ORANGE, "完成 CPU/RRAM 选择 x CPU/RRAM 预编码的 2 x 2 对照；比较直接 7/8/9 编码与端点差分编码；保存校准前后结果；记录位展开、seg_h、read_repeats 对误差和时间的影响。"),
        ("4. 统计学缺口", RED, "至少进行 10 次独立重新写入，每次完整保存八区域权重、H * F、配对、F_sel * S 和 Sum-rate。当前 3 次 trial 使用同一已编程权重，只能表征短时读出和运行重复性。"),
        ("5. Nature Electronics 级硬件证据", PURPLE, "补板卡与芯片照片、供电功耗、一次 MVM 延迟、吞吐率、能量/MAC、单次 ADC rail-hit 计数、温度/漂移，以及与公平数字基线的能效比较。若暂缺这些数据，Nature Communications 的算法-硬件系统叙事更稳妥。"),
    ]
    y = 750
    for title, color, body in sections:
        c.setFillColor(color)
        c.roundRect(40, y - 24, 515, 26, 6, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("CN", 10)
        c.drawString(52, y - 16, title)
        h = paragraph(c, body, 52, y - 38, 490, STYLE_HEAD)
        y -= h + 88
    draw_header_footer(c, page_no, "synthesis")
    c.showPage()


def draw_references(c, page_no):
    c.setFillColor(DARK)
    c.setFont("CN", 18)
    c.drawString(38, 802, "相关 CIM 论文与图形设计参照")
    refs = [
        "1. Yao et al. Parallel in-memory wireless computing. Nature Electronics (2023). https://www.nature.com/articles/s41928-023-00965-5",
        "2. Wan et al. A compute-in-memory chip based on resistive random-access memory. Nature (2022). https://www.nature.com/articles/s41586-022-04992-8",
        "3. Li et al. 4K-memristor analog-grade passive crossbar circuit. Nature Communications (2021). https://www.nature.com/articles/s41467-021-25455-0",
        "4. A full-stack memristor-based computation-in-memory system with software-hardware co-development. Nature Communications (2025). https://www.nature.com/articles/s41467-025-57183-0",
        "5. Achieving high precision in analog in-memory computing systems. npj Unconventional Computing (2025). https://www.nature.com/articles/s44335-025-00044-2",
    ]
    y = 750
    for ref in refs:
        c.setFillColor(PALE)
        c.roundRect(42, y - 74, 511, 82, 8, fill=1, stroke=0)
        paragraph(c, ref, 58, y - 10, 478, STYLE_HEAD)
        y -= 105
    paragraph(c, "图形方法说明：本报告中的科学图由 generate_im_bf_figs.mjs 读取归档 CSV/JSON 后生成 SVG 矢量源图，并由同一 SVG 渲染为 300 dpi PNG。SVG 中的文字、线条、标记和坐标为矢量；热图作为原始离散阵列的嵌入无损栅格层。", 48, 200, 499, STYLE_HEAD)
    paragraph(c, "建议正式投稿前将最终主图重新组合为 6 个多面板 PDF/SVG，并在图注中逐项给出样本数、是否重新编程、误差条定义、功率归一化、校准数据划分和代码版本。", 48, 116, 499, STYLE_HEAD)
    draw_header_footer(c, page_no, "references")
    c.showPage()


def build():
    c = canvas.Canvas(str(OUT_PDF), pagesize=A4, pageCompression=1)
    c.setTitle("RRAM IM-BF 逐图学术解读")
    c.setAuthor("HE-100 beamforming experiment analysis")
    draw_cover(c)
    page_no = 2
    draw_executive_summary(c, page_no)
    page_no += 1
    for idx, fig in enumerate(FIGURES, start=1):
        draw_figure_page(c, page_no, idx, fig)
        page_no += 1
    draw_synthesis(c, page_no)
    page_no += 1
    draw_references(c, page_no)
    c.save()
    print(OUT_PDF)


if __name__ == "__main__":
    build()
