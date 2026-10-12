# -*- coding: utf-8 -*-
"""Exp2 t6 / Group D1: write Fr/Fi once (cycle=40), freeze B3(8,4)+it=48, sweep COL_W."""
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

RUN_ID = "t6_20260820_103345"
PROG_CYCLE = 40
IT_STAR = 48  # t5: 48/56/63 slope almost same; use t4/t5 anchor
NB_H, NB_W = 8, 4
COL_LIST = (32, 16, 8, 4, 1)  # 32 = t5 whole-window anchor
NT = NC = 32
SEED = 1
CHIP = DEFAULT_CHIP_ID
out_dir = Path(f"/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming/exp2_{RUN_ID}")
out_dir.mkdir(parents=True, exist_ok=True)

B, K, alpha, swap_pass, nb_slnr = 16, 8, 0.8, 1, 16
fc, bw, nf_db, ptx_dbm = 3.5e9, 20e6, 9, 30
p_stream_w = 10 ** ((ptx_dbm - 30) / 10) / K
noise_w = 10 ** (((-174 + 10 * np.log10(bw) + nf_db) - 30) / 10)
cfg = dict(h_bs=10, h_ut=1.5, d_min=10, d_max=250, sector_deg=120, l_min=1, l_max=8)

summary = {
    "run_id": RUN_ID,
    "purpose": "D1 column windows COL_W on B3 after t5 cycle=40 failed to rescue slope",
    "t5_ref": {"nb": [8, 4], "it": 48, "prog_cycle": 40, "col_w": 32,
               "pearson_r": 0.825, "slope": 0.236},
    "frozen": {
        "nb_h": NB_H, "nb_w": NB_W, "it_time": IT_STAR, "prog_cycle": PROG_CYCLE,
        "nt": NT, "nc": NC, "chip_id": CHIP, "seed": SEED, "seg_h": 32,
        "write_once": True,
    },
    "col_list": list(COL_LIST),
    "rram": {},
}


def metrics(cpu_mac, rram_mac):
    a = np.asarray(cpu_mac, dtype=np.float64).ravel()
    b = np.asarray(rram_mac, dtype=np.float64).ravel()
    if a.std() > 0 and b.std() > 0:
        r = float(np.corrcoef(a, b)[0, 1])
        coef = np.polyfit(a, b, 1)
        slope, intercept = float(coef[0]), float(coef[1])
    else:
        r, slope, intercept = float("nan"), float("nan"), float("nan")
    big = np.abs(a) >= 5
    if big.any():
        sign_big = float(np.mean(np.sign(a[big]) == np.sign(b[big])))
        wiped = int(np.sum((np.abs(a) >= 5) & (b == 0)))
        n_big = int(np.sum(big))
    else:
        sign_big, wiped, n_big = float("nan"), 0, 0
    cpu_abs = float(np.max(np.abs(a))) if a.size else 0.0
    rram_abs = float(np.max(np.abs(b))) if b.size else 0.0
    ratio = (rram_abs / cpu_abs) if cpu_abs > 0 else float("nan")
    diff = b - a
    return {
        "pearson_r": r, "slope": slope, "intercept": intercept,
        "max_abs_diff": float(np.max(np.abs(diff))) if diff.size else 0.0,
        "mae": float(np.mean(np.abs(diff))) if diff.size else 0.0,
        "big_peak_sign_match": sign_big, "big_peak_wiped_to_zero": wiped,
        "cpu_n_big_peak": n_big,
        "cpu_nonzero": int(np.count_nonzero(cpu_mac)),
        "rram_nonzero": int(np.count_nonzero(rram_mac)),
        "cpu_absmax": int(cpu_abs), "rram_absmax": int(rram_abs),
        "absmax_ratio": ratio,
    }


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
    power_int = mac_r ** 2 + mac_i ** 2
    scale2 = (Sh * Scb) ** 2
    noise_int = max(1, int(mround(noise_w / max(p_stream_w * scale2, np.finfo(float).eps))))
    users, codes, score = slnr_swap_select(power_int, K, alpha, noise_int, swap_pass, nb_slnr)
    w = (Fr[:, codes] + 1j * Fi[:, codes]) * Scb
    w /= np.maximum(np.linalg.norm(w, axis=0, keepdims=True), np.finfo(float).eps)
    sum_rate = calc_sum_rate(H[users], w, noise_w, p_stream_w)
    return float(sum_rate), float(score)


print("=" * 60)
print(f"[Exp2-{RUN_ID}] D1 write-once + COL_W sweep  nb=8,4 it={IT_STAR} cycle={PROG_CYCLE}")
print("=" * 60)
H, ch, Hq, Fq = make_hf()
Hr, Hi = Hq["real"], Hq["imag"]
Fr, Fi = Fq["real"], Fq["imag"]
print(f"UMi: d={ch['d2d'].min():.1f}-{ch['d2d'].max():.1f}m, LOS {ch['is_los'].sum()}/{B}")
print(f"Sh={Hq['scale']:.3e}, Scb={Fq['scale']:.3e}")

print("=" * 60)
print("CPU gold: no tile")
print("=" * 60)
cpu_arr = MemristorArrayHE100(use_hw=False, chip_id=CHIP)
addr_fr, addr_fi = store_codebook(cpu_arr, Fr, Fi, prog_cycle=PROG_CYCLE)
cpu_r, cpu_i = mvm_hf(cpu_arr, Hr, Hi, addr_fr, addr_fi, it_time=1, seg_h=None, col_w=None)
save_mac_r(cpu_r, tag="cpu_nb8_4", out_dir=str(out_dir))
cpu_rate, cpu_slnr = slnr_and_rate(H, Hq, Fq, cpu_r, cpu_i)
print(f"CPU sum-rate={cpu_rate:.4f} slnr={cpu_slnr:.4f} absmax={int(np.max(np.abs(cpu_r)))}")

print("=" * 60)
print("CPU sanity: col_w=8 must match whole-window mac_r")
print("=" * 60)
cpu8_r, _ = mvm_hf(cpu_arr, Hr, Hi, addr_fr, addr_fi, it_time=1, seg_h=32, col_w=8)
same = bool(np.array_equal(np.asarray(cpu_r), np.asarray(cpu8_r)))
print("CPU col_w=32 vs col_w=8 identical:", same)
summary["cpu_col8_matches_full"] = same
summary["cpu_sum_rate"] = cpu_rate
summary["cpu_slnr"] = cpu_slnr
summary["cpu_absmax"] = int(np.max(np.abs(cpu_r)))
summary["cpu_nonzero"] = int(np.count_nonzero(cpu_r))

print("=" * 60)
print(f"RRAM write ONCE Fr/Fi 32x32 prog_cycle={PROG_CYCLE}")
print("=" * 60)
hw = MemristorArrayHE100(use_hw=True, chip_id=CHIP)
addr_fr, addr_fi = store_codebook(hw, Fr, Fi, prog_cycle=PROG_CYCLE)
print("write done, start COL_W sweep (no rewrite)")

for cw in COL_LIST:
    print("=" * 60)
    print(f"RRAM COL_W={cw} it={IT_STAR} nb=8,4 (weights already written)")
    print("=" * 60)
    rram_r, rram_i = mvm_hf(
        hw, Hr, Hi, addr_fr, addr_fi, it_time=IT_STAR, seg_h=32, col_w=cw,
    )
    save_mac_r(rram_r, tag=f"rram_nb8_4_col{cw}", out_dir=str(out_dir))
    save_mac_r_compare(
        cpu_r, rram_r, out_dir=str(out_dir), tag=f"cpu_vs_rram_nb8_4_col{cw}",
    )
    rate, slnr = slnr_and_rate(H, Hq, Fq, rram_r, rram_i)
    m = metrics(cpu_r, rram_r)
    m["sum_rate"] = rate
    m["slnr"] = slnr
    m["col_w"] = int(cw)
    m["n_calc_per_real_mvm"] = int(np.ceil(NT / cw))
    summary["rram"][str(cw)] = m
    print(
        f"[COL_W={cw}] r={m['pearson_r']:.6f} slope={m['slope']:.6f} "
        f"ratio={m['absmax_ratio']:.4f} wiped={m['big_peak_wiped_to_zero']} "
        f"rram_absmax={m['rram_absmax']}"
    )

s32 = summary["rram"]["32"]["slope"]
best_cw = max(COL_LIST, key=lambda c: summary["rram"][str(c)]["slope"])
best_s = summary["rram"][str(best_cw)]["slope"]
delta = best_s - s32
summary["best_col_w_by_slope"] = int(best_cw)
summary["slope_gain_vs_col32"] = float(delta)
summary["success_slope_plus_0p15"] = delta >= 0.15
summary["success_slope_gt_0p5"] = best_s > 0.5
summary["anchor_vs_t5"] = {
    "t5_r": 0.825, "t5_slope": 0.236,
    "d1_32_r": summary["rram"]["32"]["pearson_r"],
    "d1_32_slope": summary["rram"]["32"]["slope"],
}

(out_dir / "correlation_summary.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
)
print("DONE")
print(json.dumps(summary, indent=2, ensure_ascii=False))
