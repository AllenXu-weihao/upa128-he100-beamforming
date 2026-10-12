# -*- coding: utf-8 -*-
"""Exp2 t8: Phase0 readback multiply + Phase1 D3 two-slice calibrated add.

Frozen: B3(8,4), cycle=40, it=48, COL_W=32, SEG_H=4 (D2 practical point).
Forbidden: treating y1+y2 as the D3 result. Report it only as a bad-merge control.
"""
from pathlib import Path
import json
import numpy as np

from BF_Memristor import (
    DEFAULT_CHIP_ID,
    MemristorArrayHE100,
    calc_sum_rate,
    mround,
    mvm_hf,
    quantize_complex,
    save_mac_r,
    save_mac_r_compare,
    slnr_swap_select,
    store_codebook,
    umi_sc_channel,
)

RUN_ID = "t8_20260820_104811"
PROG_CYCLE = 40
IT_STAR = 48
NB_H, NB_W = 8, 4
COL_W = 32
SEG_H = 4  # D2-4: r=0.982, slope=0.674; remaining gap is amplitude
NT = NC = 32
SEED = 1
CHIP = DEFAULT_CHIP_ID
W_MIN, W_MAX = -8, 7
out_dir = Path(f"/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming/exp2_{RUN_ID}")
out_dir.mkdir(parents=True, exist_ok=True)

B, K, alpha, swap_pass, nb_slnr = 16, 8, 0.8, 1, 16
fc, bw, nf_db, ptx_dbm = 3.5e9, 20e6, 9, 30
p_stream_w = 10 ** ((ptx_dbm - 30) / 10) / K
noise_w = 10 ** (((-174 + 10 * np.log10(bw) + nf_db) - 30) / 10)
cfg = dict(h_bs=10, h_ut=1.5, d_min=10, d_max=250, sector_deg=120, l_min=1, l_max=8)

summary = {
    "run_id": RUN_ID,
    "purpose": "Phase0 readback mul; Phase1 D3 two-slice calibrated add on B3",
    "working_point": "B2(8,2)+it=48 or 63; this run only probes B3 residual",
    "t7_ref": {"seg_h": 4, "pearson_r": 0.982, "slope": 0.674},
    "frozen": {
        "nb_h": NB_H, "nb_w": NB_W, "it_time": IT_STAR, "prog_cycle": PROG_CYCLE,
        "nt": NT, "nc": NC, "chip_id": CHIP, "seed": SEED,
        "col_w": COL_W, "seg_h": SEG_H,
    },
}


def metrics(cpu_mac, other):
    a = np.asarray(cpu_mac, dtype=np.float64).ravel()
    b = np.asarray(other, dtype=np.float64).ravel()
    if a.std() > 0 and b.std() > 0:
        r = float(np.corrcoef(a, b)[0, 1])
        coef = np.polyfit(a, b, 1)
        slope, intercept = float(coef[0]), float(coef[1])
    else:
        r, slope, intercept = float("nan"), float("nan"), float("nan")
    big = np.abs(a) >= 5
    if big.any():
        sign_big = float(np.mean(np.sign(a[big]) == np.sign(b[big])))
        wiped = int(np.sum((np.abs(a) >= 5) & (np.abs(b) < 1e-12)))
        n_big = int(np.sum(big))
    else:
        sign_big, wiped, n_big = float("nan"), 0, 0
    cpu_abs = float(np.max(np.abs(a))) if a.size else 0.0
    oth_abs = float(np.max(np.abs(b))) if b.size else 0.0
    ratio = (oth_abs / cpu_abs) if cpu_abs > 0 else float("nan")
    diff = b - a
    return {
        "pearson_r": r, "slope": slope, "intercept": intercept,
        "max_abs_diff": float(np.max(np.abs(diff))) if diff.size else 0.0,
        "mae": float(np.mean(np.abs(diff))) if diff.size else 0.0,
        "big_peak_sign_match": sign_big, "big_peak_wiped_to_zero": wiped,
        "cpu_n_big_peak": n_big,
        "cpu_nonzero": int(np.count_nonzero(cpu_mac)),
        "other_nonzero": int(np.count_nonzero(other)),
        "cpu_absmax": int(round(cpu_abs)), "other_absmax": int(round(oth_abs)),
        "absmax_ratio": ratio,
    }


def w_metrics(target, readback):
    a = np.asarray(target, np.int32).ravel()
    b = np.asarray(readback, np.int32).ravel()
    return {
        "exact_match": float(np.mean(a == b)),
        "mae": float(np.mean(np.abs(a.astype(np.float64) - b))),
        "max_abs_diff": int(np.max(np.abs(a - b))),
        "n": int(a.size),
        "target_absmax": int(np.max(np.abs(a))),
        "readback_absmax": int(np.max(np.abs(b))),
    }


def split_int4(W):
    W = np.asarray(W, np.int32)
    W1 = np.clip(np.trunc(W / 2.0), W_MIN, W_MAX).astype(np.int32)
    W2 = np.clip(W - W1, W_MIN, W_MAX).astype(np.int32)
    return W1.astype(np.int8), W2.astype(np.int8)


def fit_ab(cpu, y):
    a = np.asarray(cpu, np.float64).ravel()
    b = np.asarray(y, np.float64).ravel()
    if a.std() < 1e-12 or b.std() < 1e-12:
        return float("nan"), float("nan")
    sl, itc = np.polyfit(a, b, 1)
    return float(sl), float(itc)


def cpu_mvm(Fr, Fi, Hr, Hi):
    arr = MemristorArrayHE100(use_hw=False, chip_id=CHIP)
    addr_fr, addr_fi = store_codebook(arr, Fr, Fi, prog_cycle=1)
    return mvm_hf(arr, Hr, Hi, addr_fr, addr_fi, it_time=1, seg_h=None, col_w=None)


def live_write_mvm(hw, Fr, Fi, Hr, Hi):
    addr_fr, addr_fi = store_codebook(hw, Fr, Fi, prog_cycle=PROG_CYCLE)
    mac = mvm_hf(
        hw, Hr, Hi, addr_fr, addr_fi,
        it_time=IT_STAR, seg_h=SEG_H, col_w=COL_W,
    )
    return mac, addr_fr, addr_fi


def make_hf():
    rng = np.random.default_rng(SEED)
    H, ch = umi_sc_channel(B, NT, fc, cfg, rng)
    u = -1 + 2 * np.arange(NC) / NC
    F = np.exp(-1j * np.pi * np.arange(NT)[:, None] * u) / np.sqrt(NT)
    Hq = quantize_complex(H, NB_H)
    Fq = quantize_complex(F, NB_W)
    return H, ch, Hq, Fq


def slnr_and_rate(H, Hq, Fq, mac_r, mac_i):
    Sh, Scb = Hq["scale"], Fq["scale"]
    Fr, Fi = Fq["real"], Fq["imag"]
    power_int = np.asarray(mac_r, np.float64) ** 2 + np.asarray(mac_i, np.float64) ** 2
    scale2 = (Sh * Scb) ** 2
    noise_int = max(1, int(mround(noise_w / max(p_stream_w * scale2, np.finfo(float).eps))))
    users, codes, score = slnr_swap_select(power_int, K, alpha, noise_int, swap_pass, nb_slnr)
    w = (Fr[:, codes] + 1j * Fi[:, codes]) * Scb
    w /= np.maximum(np.linalg.norm(w, axis=0, keepdims=True), np.finfo(float).eps)
    sum_rate = calc_sum_rate(H[users], w, noise_w, p_stream_w)
    return float(sum_rate), float(score)


print("=" * 60)
print(f"[Exp2-{RUN_ID}] P0 readback + P1 D3  nb=8,4 it={IT_STAR} SEG_H={SEG_H} COL_W={COL_W}")
print("=" * 60)
H, ch, Hq, Fq = make_hf()
Hr, Hi = Hq["real"], Hq["imag"]
Fr, Fi = Fq["real"].astype(np.int8), Fq["imag"].astype(np.int8)
print(f"UMi: d={ch['d2d'].min():.1f}-{ch['d2d'].max():.1f}m, LOS {ch['is_los'].sum()}/{B}")

cpu_r, cpu_i = cpu_mvm(Fr, Fi, Hr, Hi)
save_mac_r(cpu_r, tag="cpu_full", out_dir=str(out_dir))
print(f"CPU full absmax={int(np.max(np.abs(cpu_r)))} nz={int(np.count_nonzero(cpu_r))}")

print("=" * 60)
print("Phase 0: write FULL Fr/Fi, live MVM, readback multiply")
print("=" * 60)
hw = MemristorArrayHE100(use_hw=True, chip_id=CHIP)
(live_r, live_i), addr_fr, addr_fi = live_write_mvm(hw, Fr, Fi, Hr, Hi)
save_mac_r(live_r, tag="rram_full_seg4", out_dir=str(out_dir))
save_mac_r_compare(cpu_r, live_r, out_dir=str(out_dir), tag="cpu_vs_rram_full")

Fr_rb = np.asarray(hw.get_weight_int4(addr_fr), np.int8)
Fi_rb = np.asarray(hw.get_weight_int4(addr_fi), np.int8)
np.save(out_dir / "Fr_written.npy", Fr)
np.save(out_dir / "Fi_written.npy", Fi)
np.save(out_dir / "Fr_readback.npy", Fr_rb)
np.save(out_dir / "Fi_readback.npy", Fi_rb)

rb_r, rb_i = cpu_mvm(Fr_rb, Fi_rb, Hr, Hi)
save_mac_r(rb_r, tag="cpu_readback", out_dir=str(out_dir))
save_mac_r_compare(cpu_r, rb_r, out_dir=str(out_dir), tag="cpu_vs_readback")
save_mac_r_compare(rb_r, live_r, out_dir=str(out_dir), tag="readback_vs_live")

p0 = {
    "live_vs_cpu_orig": metrics(cpu_r, live_r),
    "readback_cpu_vs_cpu_orig": metrics(cpu_r, rb_r),
    "live_vs_readback_cpu": metrics(rb_r, live_r),
    "Fr_write_vs_readback": w_metrics(Fr, Fr_rb),
    "Fi_write_vs_readback": w_metrics(Fi, Fi_rb),
}
p0["live_vs_cpu_orig"]["sum_rate"], p0["live_vs_cpu_orig"]["slnr"] = slnr_and_rate(
    H, Hq, Fq, live_r, live_i)
summary["phase0_readback"] = p0
print(
    f"[P0 live vs orig] r={p0['live_vs_cpu_orig']['pearson_r']:.6f} "
    f"slope={p0['live_vs_cpu_orig']['slope']:.6f} "
    f"ratio={p0['live_vs_cpu_orig']['absmax_ratio']:.4f}"
)
print(
    f"[P0 rbCPU vs orig] r={p0['readback_cpu_vs_cpu_orig']['pearson_r']:.6f} "
    f"slope={p0['readback_cpu_vs_cpu_orig']['slope']:.6f} "
    f"Fr_match={p0['Fr_write_vs_readback']['exact_match']:.4f} "
    f"Fi_match={p0['Fi_write_vs_readback']['exact_match']:.4f}"
)
print(
    f"[P0 live vs rbCPU] r={p0['live_vs_readback_cpu']['pearson_r']:.6f} "
    f"slope={p0['live_vs_readback_cpu']['slope']:.6f}"
)

print("=" * 60)
print("Phase 1 D3: split int4, write W1 then W2, calibrated add")
print("=" * 60)
Fr1, Fr2 = split_int4(Fr)
Fi1, Fi2 = split_int4(Fi)
recon_ok = bool(np.array_equal(Fr1.astype(np.int32) + Fr2, Fr) and
                np.array_equal(Fi1.astype(np.int32) + Fi2, Fi))
print("W1+W2 == W:", recon_ok,
      "Fr1 absmax", int(np.max(np.abs(Fr1))), "Fr2 absmax", int(np.max(np.abs(Fr2))))
np.save(out_dir / "Fr1.npy", Fr1)
np.save(out_dir / "Fr2.npy", Fr2)
np.save(out_dir / "Fi1.npy", Fi1)
np.save(out_dir / "Fi2.npy", Fi2)

cpu1_r, cpu1_i = cpu_mvm(Fr1, Fi1, Hr, Hi)
cpu2_r, cpu2_i = cpu_mvm(Fr2, Fi2, Hr, Hi)
cpu_sum_r = cpu1_r.astype(np.int64) + cpu2_r.astype(np.int64)
cpu_slices_match_full = bool(np.array_equal(cpu_sum_r, cpu_r.astype(np.int64)))
print("CPU (W1)+CPU(W2) == CPU(W):", cpu_slices_match_full)
save_mac_r(cpu1_r, tag="cpu_slice1", out_dir=str(out_dir))
save_mac_r(cpu2_r, tag="cpu_slice2", out_dir=str(out_dir))

print("--- write slice 1 ---")
(y1_r, y1_i), _, _ = live_write_mvm(hw, Fr1, Fi1, Hr, Hi)
save_mac_r(y1_r, tag="rram_slice1", out_dir=str(out_dir))
save_mac_r_compare(cpu1_r, y1_r, out_dir=str(out_dir), tag="cpu_vs_rram_slice1")

print("--- write slice 2 ---")
(y2_r, y2_i), _, _ = live_write_mvm(hw, Fr2, Fi2, Hr, Hi)
save_mac_r(y2_r, tag="rram_slice2", out_dir=str(out_dir))
save_mac_r_compare(cpu2_r, y2_r, out_dir=str(out_dir), tag="cpu_vs_rram_slice2")

raw_r = y1_r.astype(np.int64) + y2_r.astype(np.int64)
raw_i = y1_i.astype(np.int64) + y2_i.astype(np.int64)
save_mac_r(raw_r, tag="rram_raw_y1y2", out_dir=str(out_dir))
save_mac_r_compare(cpu_r, raw_r, out_dir=str(out_dir), tag="cpu_vs_rram_raw_y1y2")

a1, b1 = fit_ab(cpu1_r, y1_r)
a2, b2 = fit_ab(cpu2_r, y2_r)
print(f"fit slice1 y≈{a1:.6f}*cpu+{b1:.3f}")
print(f"fit slice2 y≈{a2:.6f}*cpu+{b2:.3f}")
if abs(a1) < 1e-8 or abs(a2) < 1e-8:
    raise SystemExit("slice slope ~0, cannot calibrate")
hat_r = (y1_r.astype(np.float64) - b1) / a1 + (y2_r.astype(np.float64) - b2) / a2
np.save(out_dir / "mac_r_hat.npy", hat_r)
np.savetxt(out_dir / "mac_r_hat.csv", hat_r, delimiter=",", fmt="%.6f")
save_mac_r_compare(cpu_r, hat_r, out_dir=str(out_dir), tag="cpu_vs_mac_hat")

m_s1 = metrics(cpu1_r, y1_r)
m_s2 = metrics(cpu2_r, y2_r)
m_raw = metrics(cpu_r, raw_r)
m_hat = metrics(cpu_r, hat_r)
m_hat["sum_rate"], m_hat["slnr"] = slnr_and_rate(H, Hq, Fq, hat_r, raw_i)
p1 = {
    "recon_W1_plus_W2_eq_W": recon_ok,
    "cpu_slices_sum_eq_full": cpu_slices_match_full,
    "fit_a1": a1, "fit_b1": b1, "fit_a2": a2, "fit_b2": b2,
    "y1_vs_cpu1": m_s1,
    "y2_vs_cpu2": m_s2,
    "raw_y1y2_vs_cpu_full": m_raw,
    "mac_hat_vs_cpu_full": m_hat,
}
p1["hd5_hat_r_ge_slice1"] = m_hat["pearson_r"] >= m_s1["pearson_r"]
p1["hd5_raw_r_lt_hat"] = m_raw["pearson_r"] < m_hat["pearson_r"]
p1["hat_slope_gt_live_full"] = m_hat["slope"] > p0["live_vs_cpu_orig"]["slope"]
p1["success_hat_slope_gt_0p85"] = m_hat["slope"] > 0.85
summary["phase1_d3"] = p1

print(
    f"[D3 y1 vs cpu1] r={m_s1['pearson_r']:.6f} slope={m_s1['slope']:.6f} "
    f"ratio={m_s1['absmax_ratio']:.4f}"
)
print(
    f"[D3 y2 vs cpu2] r={m_s2['pearson_r']:.6f} slope={m_s2['slope']:.6f} "
    f"ratio={m_s2['absmax_ratio']:.4f}"
)
print(
    f"[D3 RAW y1+y2 vs full] r={m_raw['pearson_r']:.6f} slope={m_raw['slope']:.6f} "
    f"ratio={m_raw['absmax_ratio']:.4f}   (control, not the result)"
)
print(
    f"[D3 HAT vs full] r={m_hat['pearson_r']:.6f} slope={m_hat['slope']:.6f} "
    f"ratio={m_hat['absmax_ratio']:.4f}"
)

(out_dir / "correlation_summary.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
)
print("DONE")
print(json.dumps(summary, indent=2, ensure_ascii=False))
