#!/usr/bin/env python
"""Fig.3-5 target vs RRAM-measured beamforming panels.

Uses the verified 20260915 UPA128 / HE-100 campaign. That script SHA256
matches the archived run and the digital path reprints 32.953 bit/s/Hz.
The chip_id=1 codebook was overwritten by later CIM characterization, so
these panels are archived RRAM measurements, not a live 2026-09-28 query.
"""
from __future__ import print_function

import json
import shutil
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXP = (
    ROOT / "BF-RRAM-python" / "板上代码"
    / "20260915_2205_UPA128_HE100_915_1完整复现"
    / "01_UPA128_部署与结果" / "UPA128_HE100_results"
    / "20260915_213332_003759_20260915_1_UPA128_he100"
)
SCRIPT = EXP.parent.parent / "UPA128_HE100_20260915.py"

BLUE = "#0072B2"
GREEN = "#009E73"
ORANGE = "#E69F00"
RED = "#D55E00"
GRAY = "#4D4D4D"
PHASE_AMP_FRAC = 0.12


def csv(path):
    return np.loadtxt(path, delimiter=",")


def ccsv(folder, stem):
    folder = Path(folder)
    npy = folder / (stem + ".npy")
    if npy.exists():
        return np.load(npy)
    real = csv(folder / (stem + "_real.csv"))
    imag = csv(folder / (stem + "_imag.csv"))
    return real + 1j * imag


def geometry():
    nh, nv = 16, 8
    h = np.arange(nh, dtype=float) - (nh - 1) / 2.0
    v = np.arange(nv, dtype=float) - (nv - 1) / 2.0
    ih = np.tile(h, nv)
    iv = np.repeat(v, nh)
    uh = -1.0 + 2.0 * np.arange(nh) / nh
    uv = -1.0 + 2.0 * np.arange(nv) / nv
    uh_grid = np.tile(uh, nv)
    uv_grid = np.repeat(uv, nh)
    visible = (uh_grid ** 2 + uv_grid ** 2) < 1.0 - 1e-12
    return {
        "nh": nh, "nv": nv, "ih": ih, "iv": iv,
        "uh": uh, "uv": uv, "uh_grid": uh_grid, "uv_grid": uv_grid,
        "visible": visible,
    }


def nrmse(ref, est):
    ref = np.asarray(ref, dtype=np.complex128)
    est = np.asarray(est, dtype=np.complex128)
    denom = max(float(np.linalg.norm(ref)), 1e-18)
    return float(np.linalg.norm(est - ref) / denom)


def corr(ref, est):
    a = np.asarray(ref, dtype=np.complex128).ravel()
    b = np.asarray(est, dtype=np.complex128).ravel()
    a = a - a.mean()
    b = b - b.mean()
    den = float(np.linalg.norm(a) * np.linalg.norm(b))
    if den < 1e-18:
        return 0.0
    return float(np.abs(np.vdot(a, b)) / den)


def to_aperture(vec):
    return np.asarray(vec).reshape(8, 16)


def array_factor_map(x, geo, n_u=81):
    uh = np.linspace(-1.0, 1.0, n_u)
    uv = np.linspace(-1.0, 1.0, n_u)
    UH, UV = np.meshgrid(uh, uv, indexing="xy")
    vis = UH ** 2 + UV ** 2 <= 1.0
    ih = geo["ih"][:, None, None]
    iv = geo["iv"][:, None, None]
    steer = np.exp(-1j * np.pi * (ih * UH[None] + iv * UV[None]))
    field = np.sum(np.asarray(x, dtype=np.complex128)[:, None, None] * steer, axis=0)
    power = np.abs(field) ** 2
    power = np.where(vis, power, np.nan)
    return uh, uv, power


def wrap_phase(err):
    return np.angle(np.exp(1j * err))


def save_both(fig, stem):
    fig.savefig(HERE / (stem + ".png"), dpi=300, bbox_inches="tight")
    pdf = HERE / (stem + ".pdf")
    try:
        fig.savefig(pdf, bbox_inches="tight")
    except PermissionError:
        alt = HERE / ("%s_%d.pdf" % (stem, int(np.datetime64("now").astype("datetime64[s]").astype(int))))
        try:
            fig.savefig(alt, bbox_inches="tight")
            print("PDF locked, wrote", alt)
        except PermissionError:
            print("PDF locked, PNG only:", HERE / (stem + ".png"))
    plt.close(fig)


def qam16(n_stream, n_sym, seed=20260915):
    rng = np.random.RandomState(seed)
    levels = np.asarray([-3, -1, 1, 3], dtype=float)
    re = rng.choice(levels, size=(n_stream, n_sym))
    im = rng.choice(levels, size=(n_stream, n_sym))
    s = (re + 1j * im) / np.sqrt(10.0)
    return s


def style():
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 8,
        "axes.titlesize": 9,
        "axes.labelsize": 8,
        "figure.dpi": 120,
        "savefig.dpi": 300,
        "savefig.facecolor": "white",
        "pdf.fonttype": 42,
    })


def load_bundle():
    summary = json.loads((EXP / "summary.json").read_text(encoding="utf-8"))
    geo = geometry()
    mac = ccsv(EXP / "03_digital", "mac").astype(np.complex128) if (EXP / "03_digital" / "mac.npy").exists() else (
        csv(EXP / "03_digital" / "mac_real.csv") + 1j * csv(EXP / "03_digital" / "mac_imag.csv"))
    query = ccsv(EXP / "05_query_mvm", "rram_query_complex")
    qmet = json.loads((EXP / "05_query_mvm" / "query_metrics.json").read_text(encoding="utf-8"))
    trial = EXP / "07_precoding" / "amp_32_trial_01"
    trep = json.loads((trial / "trial_result.json").read_text(encoding="utf-8"))
    F_tgt = ccsv(trial, "target_total_power")
    F_eff = ccsv(trial, "effective_total_power")
    F_raw = ccsv(trial, "effective_precoder")
    y_rram = ccsv(trial / "matlab_qpsk_payload", "rram_antenna_output")
    payload = ccsv(trial / "matlab_qpsk_payload", "symbols_base")
    map_scale = float(np.sqrt(8.0) / np.linalg.norm(F_raw, "fro"))
    y_rram_mapped = y_rram * map_scale
    y_tgt = F_tgt @ payload
    codebook = (
        csv(EXP / "01_codebook" / "codebook_ternary_real.csv")
        + 1j * csv(EXP / "01_codebook" / "codebook_ternary_imag.csv"))
    return {
        "summary": summary, "geo": geo, "mac": mac, "query": query,
        "qmet": qmet, "trial": trial, "trep": trep,
        "F_tgt": F_tgt, "F_eff": F_eff, "F_raw": F_raw,
        "y_rram": y_rram, "y_rram_mapped": y_rram_mapped, "y_tgt": y_tgt,
        "payload": payload, "codebook": codebook, "map_scale": map_scale,
    }


def pick_spread_user(mac, geo):
    """Visible-code participation ratio; NLOS user 10 is the most spread."""
    vis = geo["visible"]
    best = None
    for user in range(mac.shape[0]):
        p = np.abs(mac[user]) ** 2
        pv = p[vis]
        pr = float((pv.sum() ** 2) / (np.sum(pv ** 2) + 1e-30))
        if best is None or pr > best[0]:
            best = (pr, user)
    return best[1], best[0]


def row_db(power, floor_db=-30.0):
    power = np.asarray(power, dtype=float)
    rowmax = np.maximum(power.max(axis=1, keepdims=True), 1e-30)
    db = 10.0 * np.log10(np.maximum(power, 1e-30) / rowmax)
    return np.clip(db, floor_db, 0.0)


def user_code_heatmap(ax, matrix, cmap, title, vmin, vmax):
    n_user, n_code = matrix.shape
    im = ax.imshow(
        matrix, origin="lower", cmap=cmap, vmin=vmin, vmax=vmax,
        aspect="auto", interpolation="nearest",
        extent=(-0.5, n_code - 0.5, 0.5, n_user + 0.5))
    ax.set_xticks([0, 32, 64, 96, n_code - 1])
    ax.set_yticks(np.arange(1, n_user + 1, 2))
    ax.set_xlabel("code index")
    ax.set_ylabel("user")
    ax.set_title(title)
    return im


def fig3_query(b):
    geo = b["geo"]
    mac, query = b["mac"], b["query"]
    user, pr = pick_spread_user(mac, geo)
    b["spectrum_user_zero_based"] = user
    b["spectrum_participation"] = pr
    pow_t = np.abs(mac) ** 2
    pow_m = np.abs(query) ** 2
    db_t = row_db(pow_t)
    db_m = row_db(pow_m)
    ddb = db_m - db_t
    dlim = 10.0

    fig = plt.figure(figsize=(12.0, 8.2))
    ax1 = fig.add_subplot(2, 2, 1)
    ax1.scatter(mac.real.ravel(), query.real.ravel(), s=6, c=BLUE, alpha=0.35,
                linewidths=0, rasterized=True, label="I")
    ax1.scatter(mac.imag.ravel(), query.imag.ravel(), s=6, c=GREEN, alpha=0.35,
                linewidths=0, rasterized=True, label="Q")
    lim = np.percentile(np.abs(np.concatenate([mac.ravel(), query.ravel()])), 99.5)
    ax1.plot([-lim, lim], [-lim, lim], color=GRAY, lw=0.8, ls="--")
    ax1.set_aspect("equal")
    ax1.set_xlim(-lim, lim)
    ax1.set_ylim(-lim, lim)
    ax1.set_xlabel("CPU integer H·F   (sum of 128 terms h_n f_n)")
    ax1.set_ylabel("RRAM after tile affine cal  (same H·F units)")
    ax1.set_title("a  Query H@F   I and Q both on y = x")
    ax1.legend(frameon=False, loc="upper left")
    nrmse_q = nrmse(mac, query)
    ax1.text(0.97, 0.04,
             "units: int8 channel x ternary codebook\n"
             "I and Q share y=x because both are\n"
             "target vs measured, not an I-Q plane\n"
             "complex NRMSE %.3f   |r|=%.3f" % (nrmse_q, corr(mac, query)),
             transform=ax1.transAxes, ha="right", va="bottom", fontsize=7.0,
             bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor="#ddd"))

    ax2 = fig.add_subplot(2, 2, 2)
    ax3 = fig.add_subplot(2, 2, 3)
    ax4 = fig.add_subplot(2, 2, 4)
    sc2 = user_code_heatmap(ax2, db_t, "viridis",
                            "b  Target  dB / own peak", -30, 0)
    sc3 = user_code_heatmap(ax3, db_m, "viridis",
                            "c  RRAM  dB / own peak", -30, 0)
    sc4 = user_code_heatmap(ax4, ddb, "RdBu_r",
                            "d  RRAM minus target  dB", -dlim, dlim)
    fig.colorbar(sc2, ax=ax2, fraction=0.046, pad=0.04, label="dB")
    fig.colorbar(sc3, ax=ax3, fraction=0.046, pad=0.04, label="dB")
    fig.colorbar(sc4, ax=ax4, fraction=0.046, pad=0.04, label="dB")
    fig.suptitle(
        "Fig. 3  Query mode   16x8 UPA, complex 1-bit codebook, I/Q split mapping\n"
        "b-c: each row is one user, normalized to that row's peak. Linear |H@F|^2 is not sparse.",
        fontsize=9.5, y=0.99)
    fig.tight_layout()
    save_both(fig, "Fig3_query")
    np.savez(HERE / "data" / "fig3_query_user_response.npz",
             user_zero_based=user, participation_ratio=pr,
             target_power=pow_t, measured_power=pow_m,
             target_db=db_t, measured_db=db_m)
    return nrmse_q


def search_regular_beams(codebook, geo):
    vis = np.flatnonzero(geo["visible"])
    ih, iv = geo["ih"], geo["iv"]
    uhg, uvg = geo["uh_grid"], geo["uv_grid"]
    qpsk = np.array([1 + 1j, 1 - 1j, -1 + 1j, -1 - 1j])
    best1 = None
    for c in vis:
        steer = np.exp(-1j * np.pi * (ih * uhg[c] + iv * uvg[c]))
        f = codebook[:, c]
        rho = float(np.abs(np.vdot(f, steer)) /
                    (np.linalg.norm(f) * np.linalg.norm(steer)))
        if best1 is None or rho > best1[0]:
            best1 = (rho, int(c))
    s1 = 1 + 0j
    x1 = codebook[:, best1[1]] * s1

    idx_h = np.arange(128) % 16
    idx_v = np.arange(128) // 16
    vis_set = set(vis.tolist())
    best2 = None
    for c in vis:
        for dh, dv in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            h2, v2 = idx_h[c] + dh, idx_v[c] + dv
            if not (0 <= h2 < 16 and 0 <= v2 < 8):
                continue
            c2 = v2 * 16 + h2
            if c2 not in vis_set or c2 <= c:
                continue
            f1, f2 = codebook[:, c], codebook[:, c2]
            for a in qpsk:
                for b in qpsk:
                    x = f1 * a + f2 * b
                    mag = np.abs(x).reshape(8, 16)
                    spec = np.abs(np.fft.fft2(mag))
                    spec[0, 0] = 0
                    sparse = float(np.sort(spec.ravel())[::-1][:3].sum() /
                                   (spec.sum() + 1e-12))
                    nlev = len(np.unique(np.round(np.abs(x), 3)))
                    score = sparse - 0.01 * nlev
                    if best2 is None or score > best2[0]:
                        best2 = (score, int(c), int(c2), complex(a), complex(b), x)
    return {
        "k1_code": best1[1], "k1_s": s1, "k1_x": x1, "k1_dft_rho": best1[0],
        "k2_codes": (best2[1], best2[2]), "k2_s": (best2[3], best2[4]),
        "k2_x": best2[5], "k2_score": best2[0],
    }


def aperture_triplet(fig, gs, col, x_t, x_m, title, thresh, mag_vmax=None):
    at, am = to_aperture(x_t), to_aperture(x_m)
    mag_m = np.abs(am)
    ph_t = np.angle(at)
    ph_m = np.angle(am)
    mask = mag_m < thresh
    ph_m = np.ma.array(ph_m, mask=mask)
    dph = np.ma.array(wrap_phase(np.angle(am) - np.angle(at)), mask=mask)
    axes = [fig.add_subplot(gs[r, col]) for r in range(3)]
    im0 = axes[0].imshow(mag_m, origin="lower", cmap="magma", vmin=0, vmax=mag_vmax)
    axes[0].set_title(title + "  |x|")
    plt.colorbar(im0, ax=axes[0], fraction=0.046, pad=0.03)
    im1 = axes[1].imshow(ph_m, origin="lower", cmap="twilight", vmin=-np.pi, vmax=np.pi)
    axes[1].set_title("cyclic phase")
    im2 = axes[2].imshow(dph, origin="lower", cmap="RdBu_r", vmin=-np.pi, vmax=np.pi)
    axes[2].set_title("phase error")
    for ax in axes:
        ax.set_xticks([0, 7, 15])
        ax.set_yticks([0, 3, 7])
        ax.set_xlabel("h")
        ax.set_ylabel("v")
    return im0, im1, im2, nrmse(x_t, x_m)


def fig3_synth(b):
    found = search_regular_beams(b["codebook"], b["geo"])
    y_t, y_r = b["y_tgt"], b["y_rram_mapped"]
    sym = 0
    cases = [
        ("a  K=1 CPU codebook", found["k1_x"], found["k1_x"], True),
        ("b  K=2 CPU search", found["k2_x"], found["k2_x"], True),
        ("c  K=8 QPSK RRAM mapped", y_t[:, sym], y_r[:, sym], False),
        ("d  K=8 16QAM F_eff@s", (b["F_tgt"] @ qam16(8, 1))[:, 0],
         (b["F_eff"] @ qam16(8, 1))[:, 0], True),
    ]
    fig = plt.figure(figsize=(12.6, 8.8))
    gs = fig.add_gridspec(3, 4, hspace=0.48, wspace=0.38)
    notes = [
        "codebook |F| alphabet = {1, sqrt(2)}; this fit has no exact zeros",
        "K=1 code %d  DFT-rho=%.4f  s=%s  |x| levels %s" % (
            found["k1_code"], found["k1_dft_rho"], found["k1_s"],
            np.unique(np.round(np.abs(found["k1_x"]), 4)).tolist()),
        "K=2 codes %s  s=%s  |x| levels %s" % (
            found["k2_codes"], found["k2_s"],
            np.unique(np.round(np.abs(found["k2_x"]), 4)).tolist()),
    ]
    for col, (title, xt, xm, recon) in enumerate(cases):
        xt = np.asarray(xt).ravel()
        xm = np.asarray(xm).ravel()
        th = PHASE_AMP_FRAC * float(np.max(np.abs(xm)))
        vmax = float(np.max(np.abs(xm)))
        ims = aperture_triplet(fig, gs, col, xt, xm, title, th, mag_vmax=vmax)
        notes.append("%s NRMSE=%.4f  %s" % (
            title, ims[3], "CPU" if recon and col < 2 else ("RRAM mapped" if not recon else "F_eff recon")))
    fig.suptitle(
        "Fig. 3  Synthesis   K=1/K=2 are CPU ternary codebook (discrete |x|). "
        "K=8 QPSK is RRAM payload after total-power map. "
        "Phase masked if |x|<%.0f%% of max." % (100 * PHASE_AMP_FRAC),
        fontsize=8.5, y=1.03)
    save_both(fig, "Fig3_synth")
    (HERE / "data" / "fig3_synth_notes.txt").write_text("\n".join(notes), encoding="utf-8")
    np.savez(HERE / "data" / "fig3_synth_cpu_search.npz",
             k1_code=found["k1_code"], k1_x=found["k1_x"],
             k2_codes=np.asarray(found["k2_codes"]), k2_x=found["k2_x"])
    return notes


def fig4(b):
    y_t, y_r = b["y_tgt"], b["y_rram_mapped"]
    geo = b["geo"]
    ports = [0, 15, 64, 127]
    t = np.arange(y_r.shape[1])
    fig = plt.figure(figsize=(11.4, 9.2))
    for i, port in enumerate(ports):
        ax = fig.add_subplot(3, 2, i + 1)
        ax.plot(t, y_t[port].real, color=GRAY, lw=0.9, label="target I")
        ax.plot(t, y_r[port].real, color=BLUE, lw=0.8, alpha=0.85, label="RRAM I")
        ax.plot(t, y_t[port].imag, color=ORANGE, lw=0.9, ls="--", label="target Q")
        ax.plot(t, y_r[port].imag, color=GREEN, lw=0.8, alpha=0.85, ls="--", label="RRAM Q")
        ax.set_title("a.%d  port %d  h=%d v=%d" % (i + 1, port, port % 16, port // 16))
        ax.set_xlabel("QPSK symbol index")
        ax.set_ylabel("mapped I / Q")
        if i == 0:
            ax.legend(frameon=False, ncol=2, fontsize=6.5)
            ax.text(0.02, 0.04,
                    "RRAM mapped by sqrt(8)/||F_raw||_F = %.4g\n"
                    "(same total-power map as SE)" % b["map_scale"],
                    transform=ax.transAxes, fontsize=6.5, color=GRAY)

    mean_t = np.mean(np.abs(y_t) ** 2, axis=1)
    mean_r = np.mean(np.abs(y_r) ** 2, axis=1)
    uh, uv, Pt = array_factor_map(np.sqrt(mean_t) * np.exp(1j * np.angle(np.mean(y_t, axis=1))), geo)
    # Use per-symbol AF then average power — more honest for multi-stream.
    n_u = 81
    acc_t = np.zeros((n_u, n_u))
    acc_r = np.zeros((n_u, n_u))
    vis = None
    for s in range(y_r.shape[1]):
        u1, v1, p1 = array_factor_map(y_t[:, s], geo, n_u)
        u2, v2, p2 = array_factor_map(y_r[:, s], geo, n_u)
        acc_t += np.nan_to_num(p1, nan=0.0)
        acc_r += np.nan_to_num(p2, nan=0.0)
        vis = np.isfinite(p1)
    acc_t = np.where(vis, acc_t / y_r.shape[1], np.nan)
    acc_r = np.where(vis, acc_r / y_r.shape[1], np.nan)
    UH, UV = np.meshgrid(u1, v1, indexing="xy")

    ax_t = fig.add_subplot(3, 2, 5)
    ax_r = fig.add_subplot(3, 2, 6)
    for ax, P, title in (
            (ax_t, acc_t, "b  Target  reconstructed spatial power"),
            (ax_r, acc_r, "c  From measured RRAM output  (not OTA/RF)")
    ):
        im = ax.pcolormesh(UH, UV, 10 * np.log10(P / np.nanmax(P) + 1e-16),
                           shading="auto", cmap="inferno", vmin=-25, vmax=0)
        ax.add_patch(plt.Circle((0, 0), 1.0, fill=False, color="white", lw=0.6))
        ax.set_aspect("equal")
        ax.set_xlim(-1, 1)
        ax.set_ylim(-1, 1)
        ax.set_xlabel("uH")
        ax.set_ylabel("uV")
        ax.set_title(title)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04, label="dB")
    fig.suptitle(
        "Fig. 4  8-stream QPSK after total-power mapping   "
        "SE uses Hadamard-identified F_eff, not the payload traces\n"
        "Staged test: RRAM query -> CPU SLNR -> RRAM synth. FPGA not in this loop.",
        fontsize=9, y=0.995)
    fig.tight_layout()
    save_both(fig, "Fig4_system")
    np.savez(HERE / "data" / "fig4_sequences.npz",
             y_target=y_t, y_rram=y_r, ports=np.asarray(ports))
    np.savez(HERE / "data" / "fig4_spatial_power.npz",
             uh=u1, uv=v1, target_power=acc_t, rram_power=acc_r)


def fig5(b):
    rows = []
    for amp in (8, 16, 24, 32, 48):
        rates = []
        nrmses = []
        for trial in (1, 2, 3):
            p = EXP / "07_precoding" / ("amp_%02d_trial_%02d" % (amp, trial)) / "trial_result.json"
            d = json.loads(p.read_text(encoding="utf-8"))
            rates.append(d["rram_sum_rate_bps_per_hz"])
            nrmses.append(d["beamformer_metrics_after_total_power"]["complex_nrmse"])
        rows.append({
            "amplitude": amp,
            "nrmse_mean": float(np.mean(nrmses)),
            "nrmse_std": float(np.std(nrmses, ddof=1)),
            "se_mean": float(np.mean(rates)),
            "se_std": float(np.std(rates, ddof=1)),
        })
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.8))
    amps = [r["amplitude"] for r in rows]
    axes[0].errorbar(amps, [r["nrmse_mean"] for r in rows],
                     yerr=[r["nrmse_std"] for r in rows],
                     fmt="o-", color=BLUE, capsize=3)
    axes[0].set_xlabel("input drive amplitude")
    axes[0].set_ylabel("complex NRMSE of F")
    axes[0].set_title("a  Precoder NRMSE vs drive  (K=8, 3 repeats)")
    axes[1].errorbar(amps, [r["se_mean"] for r in rows],
                     yerr=[r["se_std"] for r in rows],
                     fmt="o-", color=GREEN, capsize=3)
    axes[1].axhline(32.953461721758, color=GRAY, ls="--", lw=0.8, label="CPU 32.953")
    axes[1].set_xlabel("input drive amplitude")
    axes[1].set_ylabel("sum-rate  bit/s/Hz")
    axes[1].set_title("b  End-to-end SE vs drive")
    axes[1].legend(frameon=False)
    fig.suptitle("Fig. 5  Accuracy   K=8 only. Latency/power not instrumented.", fontsize=9)
    fig.tight_layout()
    save_both(fig, "Fig5_accuracy")
    Path(HERE / "data" / "fig5_amplitude_table.json").write_text(
        json.dumps(rows, indent=2), encoding="utf-8")
    return rows


def write_notes(nrmse_q, synth_notes, amp_rows, b):
    user1 = int(b.get("spectrum_user_zero_based",
                      b["qmet"]["selected_users_zero_based"][0])) + 1
    mag_cb = np.unique(np.round(np.abs(b["codebook"]), 6))
    text = """# BF_FIG928 测量说明

## 四个图问题的直接回答

### 1）Query 图 a：1000 / 2000 是什么；I 和 Q 为何落在同一条 y=x

横轴不是频率，也不是符号序号。它是 **整数 MAC** `H·F = Σ_n h_n f_n`：128 个天线端口上，int8 信道样本乘三值码本再求和。

量级：int8 × {{-1,0,+1}} × 128，rms 大约 577，尾巴到 ±几千，所以轴上会出现 1000、2000。纵轴是同一条 MAC 经过分块仿射校准后的 RRAM 读出，单位相同。

I（蓝）和 Q（绿）能画在同一条 y=x 上，是因为这张图是 **目标 vs 实测**，不是 I–Q 星座。实部和虚部是同一套复数 MAC 的两个分量，校准后都应对齐 y=x。对齐得好说明实虚两路映射一致，不是“I 和 Q 被强制成同一个数”。

### 2）Query 图 d 为什么是圆，不是正方形

16×8 UPA 的 DFT 网格在 (uH, uV) 上本来是矩形。图 d 只画 **可见区** `uH² + uV² < 1`（单位圆内才能辐射）。圆外的栅格码字在物理上不可见，所以散点自然落成圆。虚线方框是完整 16×8 DFT 盒子，用来对照。

### 3）Synthesis 图 a：K=1 为什么以前有很多幅度；码本检查；K=2 CPU 搜索

上一版画的是功率归一化后的连续 `F_eff @ s`（||F||_F²=8），每个端口大约 0.088，幅度被抹成连续值，所以看起来“很多档”。那不是码本本身。

本套 128 列复数 1-bit 码本，**没有精确 0**。|F| 字母表是 {mag_cb}，即 {{1, √2}}。K=1 现在画 CPU 码本第 40 列（可见区 DFT 相关 ρ=1，指向 (uH,uV)=(0,−0.5)），整孔径 |F|=√2。

K=2 由 CPU 在相邻可见码字 × QPSK 里搜 2D-FFT 最稀疏、幅度档数尽量少的一对。结果见 data/fig3_synth_notes.txt。K=1/K=2 **没有单独上板**，图上标 CPU。K=8 QPSK 才是档案 RRAM payload，并已做与 SE 相同的总功率映射。

### 4）Fig.4 实测为什么看起来很小；SE 是不是 CPU 假的

不是 RRAM 输出太小，是上一版把 **未映射的 MAC**（rms≈111）和已经 `||F||_F²=8` 的 `F_tgt @ s`（rms≈0.32）画在一张图上，差了约 350 倍。

频谱效率路径是：Hadamard 识别得到 F_raw（RRAM 实测，不是 CPU 假造）→ `F_eff = F_raw * √8 / ||F_raw||_F` → CPU `rate_details(H, F_eff)`。SE≈31.3 用的是这块实测 F_eff，不是纯数字 F_tgt。Fig.4 现在对 payload 用 **同一把尺子** `√8/||F_raw||_F ≈ {scale:.6g}`，再和 `F_tgt @ s` 对照。

payload 识别的 F 和 Hadamard 的 F_raw 不是同一次激励，所以映射后仍有 NRMSE（约 0.10 量级），但量纲已经对齐。

## 代码核对（2026-09-28）

- 配套脚本 `UPA128_HE100_20260915.py` SHA256 = 9f0f3b33175023a49f932d785fa7e1d6f05e395c2fbf2011cd065a3e1a2ced28，与 20260915 板上运行一致。
- 今日数字复跑：Sum-rate = 32.953461721758 bit/s/Hz，用户/码字与 MATLAB 一致。
- 档案 RRAM（幅度 32，三次均值）= 31.455430 bit/s/Hz。本图用的 amp_32_trial_01 单次为 31.330 bit/s/Hz。

## 板上现状（不可当作 31.x）

- 2026-09-18/19 的 CIM 特性实验把 chip_id=1 写成随机三值，64x64 pair 又覆盖了 [0,0,64,128]。
- 2026-09-28 读回 Fr0 左上 8x16，出现 -4/-3/-1/1/3 等非端点态，码本已不在片上。
- 因此 **没有用今天的活片查询去冒充 31 点多**。Fig.3–5 的 RRAM 点全部来自 20260915_213332 那次完整写入与读出。
- 若要在当前片子上再得到 31.x，必须按原脚本 `--execute` 重新写八块窗口（prog_cycle=480）。本次未重写。

## 约定（查询/合成一致）

- 端口：16x8 UPA，水平优先，n = v*16 + h。
- 复数 1-bit 码本：实/虚分开，相邻两列端点差分 +1->[7,-8], 0->[-8,-8], -1->[-8,7]。
- 查询：Y = (Hr Fr - Hi Fi) + j (Hr Fi + Hi Fr)。分段高度 8，正负反相，三次中位数。
- 合成：F 按转置存成 8x128；Y = concat((Wr Sr - Wi Si) + j (Wi Sr + Wr Si))^T。
- 列增益：数字路径用 Q15 `1/||f||`；模拟路径用 **独立训练/验证** 仿射校准（禁止逐样本重拟合），再把 ||F||_F^2 归一到 8。
- 查询校准与验证输入分开保存在 `05_query_mvm/calibration/`。

## Fig.3

- 查询散点：16 用户 x 128 码字的 CPU H@F 对 RRAM H@F。复 NRMSE = {nrmse_q:.4f}。
- b-d 换成 **16 用户 × 128 码字** 热力图：横轴码字索引，纵轴用户。线性 `|H@F|²` 几乎全非零，只是用户间动态范围差 4 个数量级；图上按 **每行自己的峰值归一成 dB**（地板 −30 dB），所以每个用户的码本响应都能看见。
- 合成 K=1/K=2：CPU 码本 / CPU 搜索，见 synth 笔记。
- 合成 8 流 QPSK：档案 RRAM `matlab_qpsk_payload`，已乘 √8/||F_raw||_F。
- 16-QAM：没有单独上板，用 F_eff @ s 重建。
- 相位图屏蔽 |x| < {thr:.0f}% 快照峰值。

## Fig.4

- 分阶段测试：RRAM 查询 -> **CPU** SLNR 用户—码字调度 -> RRAM 合成。本仓库的 FPGA 波束核 **没有** 接到这次 HE-100 会话。
- 8 流连续 128 个 QPSK 符号：目标是 F_tgt@s；RRAM 是 payload MVM 再总功率映射。
- 二维空间功率由阵列流形对映射后的复孔径做符号平均，**标注为“由实测 RRAM 输出重建”，不是射频/空口波束图**。
- 控制时序（查询/调度/配置有效/合成/输出有效）：本次没有逻辑分析仪或示波器记录 -> **缺测**。

## Fig.5

- 驱动幅度 8/16/24/32/48，各 3 次重复，K=8。NRMSE 与 SE 见 data/fig5_amplitude_table.json。
- 流数扫描（K=1/2/8）的专用 RRAM NRMSE：**缺测**（只有 K=8）。
- 查询/合成延迟、持续向量率：只有整次实验墙钟 21:33:32–22:05:22（含写入），**没有** 单向量示波器时延，不报持续吞吐。
- 功率/能量：没有功率计记录 -> **缺测**，不编造每比特能量。

## 未连接硬件

RF、PA、天线、暗室均未接入。软件重建与直接 RRAM 矩阵测量已分开标注。
""".format(
        nrmse_q=nrmse_q, user1=user1, thr=100 * PHASE_AMP_FRAC,
        mag_cb=mag_cb.tolist(), scale=b["map_scale"])
    (HERE / "MEASUREMENT_NOTES.md").write_text(text, encoding="utf-8")
    (HERE / "data" / "amp_rows.json").write_text(json.dumps(amp_rows, indent=2), encoding="utf-8")
    Path(HERE / "synth_notes.txt").write_text("\n".join(synth_notes), encoding="utf-8")


def copy_raw():
    dest = HERE / "data"
    dest.mkdir(exist_ok=True)
    pairs = [
        (EXP / "summary.json", dest / "summary_20260915.json"),
        (EXP / "00_conditions" / "metadata.json", dest / "metadata.json"),
        (EXP / "05_query_mvm" / "query_metrics.json", dest / "query_metrics.json"),
        (EXP / "08_rate" / "digital_matlab_equivalent.json", dest / "digital_se.json"),
        (SCRIPT, dest / "UPA128_HE100_20260915.py"),
    ]
    for src, dst in pairs:
        if src.exists():
            shutil.copy2(src, dst)


def main():
    style()
    (HERE / "data").mkdir(exist_ok=True)
    copy_raw()
    b = load_bundle()
    nrmse_q = fig3_query(b)
    synth_notes = fig3_synth(b)
    fig4(b)
    amp_rows = fig5(b)
    write_notes(nrmse_q, synth_notes, amp_rows, b)
    print("NRMSE_QUERY", nrmse_q)
    print("WROTE", HERE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
