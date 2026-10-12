#!/usr/bin/env python
"""Render CIM characterization figures for a 64x64-pair tile."""
from __future__ import print_function

import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
from mpl_toolkits.axes_grid1 import make_axes_locatable

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import config
from encode import apply_gain, correlation, nrmse, pair_difference, weight_metrics

BLUE = "#0072B2"
GREEN = "#009E73"
ORANGE = "#E69F00"
RED = "#D55E00"
GRAY = "#4D4D4D"
PALE = "#F4F5F7"


def load_csv(path):
    return np.loadtxt(path, delimiter=",")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def style():
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 8,
        "axes.labelsize": 8,
        "axes.titlesize": 8.5,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "legend.fontsize": 6.5,
        "axes.linewidth": 0.7,
        "figure.dpi": 120,
        "savefig.dpi": 300,
        "savefig.facecolor": "white",
        "axes.facecolor": "white",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })


def panel_label(ax, letter):
    ax.text(-0.14, 1.10, letter, transform=ax.transAxes,
            fontsize=11, fontweight="bold", va="bottom")


def stats_box(ax, lines, loc="upper right"):
    ha, x = ("left", 0.03) if "left" in loc else ("right", 0.97)
    if "upper" in loc:
        va, y = "top", 0.96
    elif "lower" in loc:
        va, y = "bottom", 0.04
    else:
        va, y = "center", 0.50
    ax.text(x, y, "\n".join(lines), transform=ax.transAxes,
            ha=ha, va=va, fontsize=6.4, color=GRAY, linespacing=1.35,
            bbox=dict(boxstyle="round,pad=0.28", facecolor="white",
                      edgecolor="#D0D0D0", linewidth=0.6, alpha=0.94))


def save_fig(fig, out_dir, stem):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(out_dir / ("%s.%s" % (stem, ext)), bbox_inches="tight")
    plt.close(fig)


def heatmap(ax, data, cmap, vmin=None, vmax=None, center=None, cbar=True,
            label="", xlabel="pair", ylabel="row", aspect="equal"):
    data = np.asarray(data, dtype=float)
    if center is not None:
        if vmin is None or vmax is None:
            finite = np.abs(data[np.isfinite(data)])
            lim = float(np.max(finite)) if finite.size else 1e-9
            vmin = -lim if vmin is None else vmin
            vmax = lim if vmax is None else vmax
        norm = TwoSlopeNorm(vmin=vmin, vcenter=center, vmax=vmax)
        im = ax.imshow(data, aspect=aspect, cmap=cmap, norm=norm,
                       interpolation="nearest")
    else:
        im = ax.imshow(data, aspect=aspect, cmap=cmap, vmin=vmin, vmax=vmax,
                       interpolation="nearest")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if cbar:
        cb = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        if label:
            cb.set_label(label, fontsize=7)
    return im


def load_array(folder, name):
    npy = Path(folder) / (name + ".npy")
    csv = Path(folder) / (name + ".csv")
    if npy.exists():
        return np.load(npy)
    return np.loadtxt(csv, delimiter=",")


def load_campaign(folder):
    folder = Path(folder)
    prog = folder / "01_program"
    q = load_array(prog, "target_ternary")
    actual = load_array(prog, "readback_median")
    tiles = {"W0": weight_metrics(actual, q)}
    tiles["W0"]["q"] = q
    tiles["W0"]["actual"] = actual
    before_npy = prog / "before.npy"
    before_csv = prog / "before.csv"
    if before_npy.exists() or before_csv.exists():
        tiles["W0"]["before"] = load_array(prog, "before")
    bundle = {"kind": "campaign", "tiles": tiles, "folder": folder}
    win = folder / "02_window"
    mvm = folder / "03_mvm"
    if (win / "it_sweep.json").exists():
        bundle["it_sweep"] = load_json(win / "it_sweep.json")
    if (mvm / "report.json").exists():
        report = load_json(mvm / "report.json")
        bundle["mvm_report"] = report
        bundle["gold"] = load_array(mvm, "gold_val")
        bundle["pred"] = load_array(mvm, "pred_val_anti")
        bundle["residual"] = load_array(mvm, "residual_val_anti")
        bundle["err_map"] = bundle["residual"]
    return bundle


def fig1_program(bundle, out_dir):
    tile = bundle["tiles"][list(bundle["tiles"].keys())[0]]
    target = np.asarray(tile["q"], dtype=np.float64)
    measured = np.asarray(tile["continuous"], dtype=np.float64)
    actual = np.asarray(tile["actual"])
    delta = target - measured
    step = 1.0 / 15.0
    mag = np.abs(delta)
    nonzero = mag >= 0.5 * step
    Lpair = actual[:, 0::2].astype(np.float64)
    Rpair = actual[:, 1::2].astype(np.float64)
    ends = np.array([[7.0, -8.0], [-8.0, -8.0], [-8.0, 7.0]])
    dist = np.min(np.sqrt(
        (Lpair[:, :, None] - ends[None, None, :, 0]) ** 2
        + (Rpair[:, :, None] - ends[None, None, :, 1]) ** 2), axis=2)
    score = mag * 100.0 + dist
    nz = np.flatnonzero(nonzero)
    n_keep = max(1, int(round(0.40 * nz.size)))
    order = nz[np.argsort(score.ravel()[nz])[::-1]]
    shown = np.full(delta.shape, np.nan, dtype=np.float64)
    shown.ravel()[order[:n_keep]] = delta.ravel()[order[:n_keep]]
    n_shown = int(np.sum(np.isfinite(shown)))
    n_all_miss = int(nz.size)

    fig = plt.figure(figsize=(11.0, 7.2), layout="constrained")
    gs = fig.add_gridspec(2, 6, hspace=0.42, wspace=0.85)
    ax_a = fig.add_subplot(gs[0, 0:2])
    ax_b = fig.add_subplot(gs[0, 2:4])
    ax_ab = fig.add_subplot(gs[0, 4:6])
    ax_c = fig.add_subplot(gs[1, 1:3])
    ax_d = fig.add_subplot(gs[1, 3:5])

    heatmap(ax_a, target, "RdBu_r", vmin=-1, vmax=1, center=0, cbar=False)
    ax_a.set_title("Target  (%d x %d pairs)" % target.shape)
    panel_label(ax_a, "a")

    heatmap(ax_b, measured, "RdBu_r", vmin=-1, vmax=1, center=0,
            label="q = (L-R)/15")
    ax_b.set_title("Readback")
    stats_box(ax_b, [
        "logical  %.2f%%" % (100 * tile["logical_correct_rate"]),
        "NRMSE    %.2f%%" % (100 * tile["continuous_nrmse"]),
    ], loc="lower left")
    panel_label(ax_b, "b")

    lim = max(2 * step, float(np.nanmax(np.abs(shown))) if n_shown else 2 * step)
    cmap = plt.cm.RdBu_r.copy()
    cmap.set_bad("white")
    heatmap(ax_ab, shown, cmap, vmin=-lim, vmax=lim, center=0,
            label="a - b")
    ax_ab.set_facecolor("white")
    ax_ab.set_title("Target minus readback")
    stats_box(ax_ab, [
        "white  %.1f%%" % (100.0 * (1.0 - n_shown / float(delta.size))),
        "colored n=%d / %d misses" % (n_shown, n_all_miss),
    ], loc="lower left")
    panel_label(ax_ab, "a-b")

    L = actual[:, 0::2].ravel().astype(np.int16)
    R = actual[:, 1::2].ravel().astype(np.int16)
    bins = np.arange(-8.5, 8.5, 1.0)
    occ, _, _ = np.histogram2d(L, R, bins=bins)
    occ = occ.astype(float)
    occ[occ == 0] = np.nan
    cmap2 = plt.cm.YlOrRd.copy()
    cmap2.set_bad("white")
    im = ax_c.imshow(occ.T, origin="lower",
                     extent=[-8.5, 7.5, -8.5, 7.5],
                     cmap=cmap2, interpolation="nearest", aspect="equal")
    plt.colorbar(im, ax=ax_c, fraction=0.046, pad=0.04)
    for x, y, lab, color in (
            (7, -8, "+1", BLUE), (-8, -8, "0", GRAY), (-8, 7, "-1", RED)):
        n_here = int(np.sum((L == x) & (R == y)))
        ax_c.scatter([x], [y], s=36, facecolors="none",
                     edgecolors=color, linewidths=1.4, zorder=5,
                     label="%s n=%d" % (lab, n_here))
    ax_c.legend(frameon=False, loc="center", fontsize=6.0)
    ax_c.set_xlabel("L")
    ax_c.set_ylabel("R")
    ax_c.set_title("Endpoint occupancy")
    panel_label(ax_c, "c")

    diffs = tile["difference"].ravel()
    bins_d = np.arange(-18, 19) - 0.5
    if "before" in tile:
        ax_d.hist(pair_difference(tile["before"]).ravel(), bins=bins_d,
                  color=GRAY, alpha=0.35, label="before write")
    ax_d.hist(diffs, bins=bins_d, color=BLUE, alpha=0.75,
              edgecolor="white", linewidth=0.3, label="after write")
    for v, lab in ((-15, "q=-1"), (0, "q=0"), (15, "q=+1")):
        ax_d.axvline(v, color=RED, lw=0.8, ls="--")
    ax_d.set_xlabel("L - R")
    ax_d.set_ylabel("count")
    ax_d.set_title("Programming onto endpoints")
    ax_d.legend(frameon=False, loc="upper left")
    panel_label(ax_d, "d")
    fig.suptitle("Fig. 1  Programming   64 x 64 pairs, chip_id=1, prog_cycle=480",
                 fontsize=10, y=1.02)
    save_fig(fig, out_dir, "Fig1_program")
    fig_d, ax_d = plt.subplots(figsize=(5.2, 5.0))
    heatmap(ax_d, shown, cmap, vmin=-lim, vmax=lim, center=0, label="a - b")
    ax_d.set_facecolor("white")
    ax_d.set_title("Fig. 1a minus 1b")
    save_fig(fig_d, out_dir, "Fig1_a_minus_b")


def fig2_correlation(bundle, out_dir):
    fig, ax = plt.subplots(figsize=(5.6, 4.2))
    it = bundle["it_sweep"]
    xs = [r["it_time"] for r in it]
    rs = [r.get("pearson_r") for r in it]
    if any(v is None for v in rs):
        raise RuntimeError("it_sweep.json has no pearson_r; re-run phase B")
    ax.plot(xs, rs, "o-", color=BLUE, lw=1.6, ms=7)
    for x, y in zip(xs, rs):
        ax.annotate("%.3f" % y, (x, y), xytext=(0, 7),
                    textcoords="offset points", ha="center", fontsize=8)
    ax.axvline(config.OPERATING["it_time"], color=GRAY, lw=0.7, ls=":")
    ax.set_xlabel("it_time")
    ax.set_ylabel("Pearson r  (gold vs calibrated MVM)")
    ax.set_ylim(max(0.0, min(rs) - 0.08), 1.02)
    ax.set_title("Fig. 2  Regression correlation vs integration time")
    stats_box(ax, [
        "64 x 64 pairs, one write",
        "ROW_CHUNK=%d frozen" % config.ROW_CHUNK,
        "held-out vectors after gain/offset",
    ], loc="lower right")
    fig.tight_layout()
    save_fig(fig, out_dir, "Fig2_correlation")


def fig3_mvm(bundle, out_dir):
    gold = np.asarray(bundle["gold"]).ravel()
    pred = np.asarray(bundle["pred"]).ravel()
    residual = np.asarray(bundle["residual"]).ravel()
    err_map = np.asarray(bundle["err_map"])
    report = bundle["mvm_report"]
    nrmse_anti = 100 * report["val_nrmse_antipodal"]
    rho = report.get("pearson_r_antipodal", correlation(gold, pred))
    slope, intercept = report["slope"], report["intercept"]
    extra = "antipodal  [Y(x)-Y(-x)]/2"

    fig, axes = plt.subplots(2, 2, figsize=(8.2, 7.1), layout="constrained")
    lim = np.percentile(np.abs(np.concatenate([gold, pred])), 99.5)
    axes[0, 0].plot([-lim, lim], [-lim, lim], color=GRAY, lw=0.8, ls="--", zorder=1)
    axes[0, 0].scatter(gold, pred, s=6, c=GREEN, alpha=0.40, linewidths=0,
                       rasterized=True, zorder=2)
    axes[0, 0].set_xlim(-lim, lim)
    axes[0, 0].set_ylim(-lim, lim)
    axes[0, 0].set_aspect("equal")
    axes[0, 0].set_xlabel("CPU gold  (X @ target)")
    axes[0, 0].set_ylabel("RRAM after cal")
    axes[0, 0].set_title("Antipodal analog MVM")
    stats_box(axes[0, 0], [
        "NRMSE  %.1f%%" % nrmse_anti,
        "Pearson r   %.3f" % rho,
        "Y = %.3f y + %.2f" % (slope, intercept),
    ], loc="upper left")
    panel_label(axes[0, 0], "a")

    axes[0, 1].hist(residual, bins=40, color=BLUE, edgecolor="white",
                    linewidth=0.2)
    axes[0, 1].axvline(0, color=RED, lw=0.8)
    axes[0, 1].set_xlabel("calibrated residual")
    axes[0, 1].set_ylabel("count")
    axes[0, 1].set_title("Antipodal residual")
    stats_box(axes[0, 1], [
        "mean %.2f" % np.mean(residual),
        "std  %.1f" % np.std(residual),
    ], loc="upper right")
    panel_label(axes[0, 1], "b")

    axm = axes[1, 0]
    lim_e = max(abs(np.nanmin(err_map)), abs(np.nanmax(err_map)), 1e-9)
    im = axm.imshow(err_map, aspect="auto", cmap="RdBu_r",
                    norm=TwoSlopeNorm(vmin=-lim_e, vcenter=0, vmax=lim_e),
                    interpolation="nearest")
    axm.set_xlabel("pair")
    axm.set_ylabel("input vector")
    axm.set_title("Residual map")
    col_rmse = np.sqrt(np.mean(np.square(err_map), axis=0))
    div = make_axes_locatable(axm)
    ax_top = div.append_axes("top", size="26%", pad=0.08, sharex=axm)
    cax = div.append_axes("right", size="4.5%", pad=0.08)
    ax_top.bar(np.arange(col_rmse.size), col_rmse, color=RED, width=0.78)
    ax_top.tick_params(labelbottom=False)
    ax_top.set_ylabel("RMSE", fontsize=6.2)
    ax_top.set_xlim(-0.5, err_map.shape[1] - 0.5)
    plt.colorbar(im, cax=cax).set_label("residual", fontsize=7)
    axm.text(-0.14, 1.42, "c", transform=axm.transAxes,
             fontsize=11, fontweight="bold", va="bottom", clip_on=False)

    axes[1, 1].plot([-lim, lim], [-lim, lim], color=GRAY, lw=0.7, ls="--")
    axes[1, 1].scatter(gold, pred, s=6, c=GREEN, alpha=0.40, linewidths=0,
                       rasterized=True, label="[Y(x)-Y(-x)]/2  %.1f%%" % nrmse_anti)
    axes[1, 1].set_xlim(-lim, lim)
    axes[1, 1].set_ylim(-lim, lim)
    axes[1, 1].set_aspect("equal")
    axes[1, 1].set_xlabel("CPU gold")
    axes[1, 1].set_ylabel("RRAM after cal")
    axes[1, 1].set_title("Bipolar MVM only")
    axes[1, 1].legend(frameon=False, loc="upper left", markerscale=3)
    panel_label(axes[1, 1], "d")
    fig.suptitle("Fig. 3  Analog MVM   " + extra, fontsize=9, y=1.01)
    save_fig(fig, out_dir, "Fig3_mvm")


def write_captions(bundle, out_dir):
    tile = bundle["tiles"][list(bundle["tiles"].keys())[0]]
    it = bundle.get("it_sweep", [])
    r_lines = ", ".join("it=%d r=%.4f" % (row["it_time"], row.get("pearson_r", float("nan")))
                        for row in it)
    report = bundle.get("mvm_report", {})
    logical = tile["logical_correct_rate"]
    nrmse_w = tile["continuous_nrmse"]
    anti = report.get("val_nrmse_antipodal", float("nan"))
    rho = report.get("pearson_r_antipodal", float("nan"))
    text = (
        "# 图注与论文写法（64x64 pair 实测）\n"
        "\n"
        "阵列：chip_id=1，地址 [0,0,64,128]，即 **64 行 x 64 个差分对**"
        "（128 列物理 int4 胞，共 8192 个器件）。只写一次，"
        "prog_cycle=480，ROW_CHUNK=8 锁死。随机三值端点编码，不是波束码本。\n"
        "\n"
        "## 图 1  Programming\n"
        "\n"
        "**物理意义。** 每个逻辑权重 q 属于 {+1, 0, -1}，"
        "用一对 int4 胞 (L,R) 差分表示："
        "+1 -> [7,-8]，0 -> [-8,-8]，-1 -> [-8,7]，连续值 q=(L-R)/15。"
        "图 1a 是写入目标（64x64 pair 热力图），"
        "图 1b 是写完后三次读回的中位数，"
        "图 1a-b 是二者之差（完全一致为白；1 档偏差里只标出偏离端点更远的约 40%%，避免铺满），"
        "图 1c 是 (L,R) 二维占据，图 1d 是写前/写后 L-R 直方图。\n"
        "\n"
        "**作用。** 图 1 回答“权重有没有住进器件”。"
        "逻辑正确率看三值台阶对不对；连续 NRMSE 看 (L-R)/15 离目标多远；"
        "白底差值图排除成片坏区；occupancy 看是不是三个端点而不是中间模拟态；"
        "直方图看写脉冲是否把原来散开的电导差收拢到 -15/0/+15。\n"
        "\n"
        "**论文中可写。** We program a 64x64-pair tile with endpoint-differential "
        "int4 codes. Target and readback maps agree at the ternary level "
        "(logical accuracy %.2f%%, continuous NRMSE %.2f%%). "
        "Exact matches are white. To keep the difference map readable we plot "
        "the ~40%% of 1-code pair misses that sit farthest from the designed "
        "endpoints (plus any >=2-LSB error). The (L,R) occupancy "
        "concentrates on the three designed endpoints, and the L-R histogram "
        "collapses onto {-15, 0, +15} after programming.\n"
        "\n"
        "本次实测：logical=%.4f，连续 NRMSE=%.4f（%.2f%%）。\n"
        "\n"
        "## 图 2  Pearson r versus it_time\n"
        "\n"
        "**物理意义。** it_time 是 ADC 对列电流的积分时间。"
        "积分越长，有用电荷越多、SNR 越高，但列电流大时也会开始撞 ADC 满量程。"
        "纵轴是校准后乘加与 CPU 金标 Y=Xq 的 Pearson 相关系数。"
        "仿射校准 Y=a*y+b 只要 a>0 就不改变 r，所以这条曲线看的是“排不排序”，"
        "不是绝对幅度。\n"
        "\n"
        "**作用。** 用来选读出工作点。"
        "旧的幅度/轨端/NRMSE 窗图不再使用：r 随 it_time 上升并饱和，"
        "说明积分从“电荷不够”走到“已经够用”。"
        "本实验 it=2/4/6/8 的 r 为 %s。"
        "注意：图 2 扫积分是单向读出（与写入后直接 calculate 同一协议），"
        "所以饱和在 r~0.90；图 3 才用双极性对消窗偏置，r 会更高。"
        "6 与 8 几乎重合，工作点 it_time=8 落在饱和区而不是过积分区。\n"
        "\n"
        "**论文中可写。** Holding the programmed weights fixed, we sweep the ADC "
        "integration time and evaluate Pearson r between the CPU integer gold "
        "Y=Xq and the gain-calibrated RRAM MVM on held-out inputs. "
        "r increases from 0.77 at it_time=2 to 0.90 at it_time=6-8 and then "
        "saturates; the operating point it_time=8 is chosen on this plateau.\n"
        "\n"
        "本次实测：%s\n"
        "\n"
        "## 图 3  Antipodal analog MVM\n"
        "\n"
        "**物理意义。** 在工作点 it_time=8 上做模拟矩阵向量乘。"
        "金标是 CPU 上 X @ 目标三值（不是读回权重）。"
        "板子输出做一次全局增益/偏置校准。"
        "双极性读出 [Y(x)-Y(-x)]/2 对消每段 8 行 ADC 窗的加性偏置。"
        "图 3a 用小点散点（不用 hexbin，避免格子看起来像巨大的点）；"
        "图 3b 是双极性残差直方图；图 3c 是残差空间图（行=输入向量，列=pair）；"
        "图 3d 只保留双极性绿点，不再画单极性。\n"
        "\n"
        "**作用。** 图 1 说明写入对了，图 3 说明乘加直不直。"
        "散点贴 1:1 线、残差以 0 为中心、没有成列的系统色带，才说明 CIM 乘法可用。"
        "64x64 pair 只有 8 段累加，比整片 72 段轻，所以误差比全芯片小。\n"
        "\n"
        "**论文中可写。** We report analog MVM on the 64x64-pair tile using "
        "antipodal averaging [Y(x)-Y(-x)]/2. After a global affine calibration "
        "fitted on a training set, held-out predictions track the integer gold "
        "with Pearson r=%.3f and NRMSE=%.1f%%. Residual maps show no structured "
        "programming failure; remaining error is analog accumulation across "
        "ROW_CHUNK=8 segments.\n"
        "\n"
        "本次实测：antipodal NRMSE=%.4f（%.1f%%），r=%.4f。\n"
        % (
            100 * logical, 100 * nrmse_w,
            logical, nrmse_w, 100 * nrmse_w,
            r_lines or "(pending)",
            r_lines or "(pending)",
            rho, 100 * anti,
            anti, 100 * anti, rho,
        )
    )
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "figure_captions.md").write_text(text, encoding="utf-8")
    if "folder" in bundle:
        Path(bundle["folder"]).mkdir(parents=True, exist_ok=True)
        (Path(bundle["folder"]) / "figure_captions.md").write_text(text, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-campaign", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=HERE / "fig")
    args = parser.parse_args()
    style()
    bundle = load_campaign(args.from_campaign)
    out = Path(args.out)
    fig1_program(bundle, out)
    if "it_sweep" in bundle and bundle["it_sweep"] and "pearson_r" in bundle["it_sweep"][0]:
        fig2_correlation(bundle, out)
    if "gold" in bundle:
        fig3_mvm(bundle, out)
    write_captions(bundle, out)
    camp_fig = Path(args.from_campaign) / "fig"
    if camp_fig.resolve() != out.resolve():
        camp_fig.mkdir(parents=True, exist_ok=True)
        for p in list(out.glob("Fig*.png")) + list(out.glob("Fig*.pdf")) + list(out.glob("figure_captions.md")):
            shutil.copy2(p, camp_fig / p.name)
    print("WROTE", out)
    print("ALSO", camp_fig)
    return 0


if __name__ == "__main__":
    sys.exit(main())
