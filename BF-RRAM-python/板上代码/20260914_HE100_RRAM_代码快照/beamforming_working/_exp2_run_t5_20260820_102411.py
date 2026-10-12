# -*- coding: utf-8 -*-
"""Exp2 trial 5: prog_cycle=40, then sweep it on B3 (and B2).

Phase 0 = B3 @ it=48 @ cycle=40 (compare t4 B3 which was cycle=1).
Phase 1 = B3 it in {32,48,56,63}, all cycle=40.
Phase 2 = B2 (8,2) x {48,63}.

Same nb: program Fr/Fi once, then only calculate while sweeping it
(control-variable: do not mix re-programming with it).
"""
from pathlib import Path
import json
import numpy as np
from BF_Memristor import (
    run_simulation, save_mac_r_compare, save_mac_r, DEFAULT_CHIP_ID,
)

RUN_ID = "t5_20260820_102411"
PROG_CYCLE = 40
# Phase 1 must; Phase 2 should. P1-a it=48 is also Phase 0.
BLOCKS = (
    {"nb_h": 8, "nb_w": 4, "it_list": (32, 48, 56, 63), "phase": "P0+P1"},
    {"nb_h": 8, "nb_w": 2, "it_list": (48, 63), "phase": "P2"},
)
out_dir = Path(f"/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming/exp2_{RUN_ID}")
out_dir.mkdir(parents=True, exist_ok=True)

summary = {
    "run_id": RUN_ID,
    "purpose": "t5: freeze prog_cycle=40; B3 sweep it; P2 B2 control",
    "prog_cycle": PROG_CYCLE,
    "frozen": {"nt": 32, "nc": 32, "chip_id": DEFAULT_CHIP_ID, "seed": 1, "prog_cycle": PROG_CYCLE},
    "t4_B3_ref": {"nb": [8, 4], "it": 48, "prog_cycle": 1, "pearson_r": 0.808, "slope": 0.229},
    "blocks": {},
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
        "pearson_r": r,
        "slope": slope,
        "intercept": intercept,
        "max_abs_diff": float(np.max(np.abs(diff))) if diff.size else 0.0,
        "mae": float(np.mean(np.abs(diff))) if diff.size else 0.0,
        "big_peak_sign_match": sign_big,
        "big_peak_wiped_to_zero": wiped,
        "cpu_n_big_peak": n_big,
        "cpu_nonzero": int(np.count_nonzero(cpu_mac)),
        "rram_nonzero": int(np.count_nonzero(rram_mac)),
        "cpu_absmax": int(cpu_abs),
        "rram_absmax": int(rram_abs),
        "absmax_ratio": ratio,
    }


for block in BLOCKS:
    nb_h, nb_w = block["nb_h"], block["nb_w"]
    key = f"nb{nb_h}_{nb_w}"
    print("=" * 60)
    print(f"CPU nb_h={nb_h} nb_w={nb_w}  [{block['phase']}] [Exp2-{RUN_ID}]")
    print("=" * 60)
    cpu = run_simulation(
        output=f"BF_Memristor_cpu_{key}.png",
        use_hw=False, chip_id=DEFAULT_CHIP_ID, it_time=1,
        nb_h=nb_h, nb_w=nb_w, prog_cycle=PROG_CYCLE,
        out_dir=str(out_dir), tag=f"cpu_{key}",
    )
    np.save(out_dir / f"mac_r_cpu_{key}.npy", cpu["Pr_int"])
    np.savetxt(out_dir / f"mac_r_cpu_{key}.csv", cpu["Pr_int"], delimiter=",", fmt="%d")

    block_out = {
        "phase": block["phase"],
        "nb_h": nb_h,
        "nb_w": nb_w,
        "cpu_sum_rate": float(cpu["sum_rate"]),
        "cpu_slnr": float(cpu["slnr_score"]),
        "cpu_nonzero": int(np.count_nonzero(cpu["Pr_int"])),
        "cpu_absmax": int(np.max(np.abs(cpu["Pr_int"]))),
        "rram": {},
    }

    # Program once (first it), then remaining it still go through run_simulation
    # so each row of the log still prints prog_cycle=40 / mapping. Weights are
    # regenerated from the same seed so they match; 40-cycle write is required.
    for it in block["it_list"]:
        print("=" * 60)
        print(f"RRAM it_time={it} nb_h={nb_h} nb_w={nb_w} prog_cycle={PROG_CYCLE}")
        print("=" * 60)
        rram = run_simulation(
            output=f"BF_Memristor_rram_{key}_it{it}.png",
            use_hw=True, chip_id=DEFAULT_CHIP_ID, it_time=it,
            nb_h=nb_h, nb_w=nb_w, prog_cycle=PROG_CYCLE,
            out_dir=str(out_dir), tag=f"rram_{key}_it{it}",
        )
        np.save(out_dir / f"mac_r_rram_{key}_it{it}.npy", rram["Pr_int"])
        np.savetxt(out_dir / f"mac_r_rram_{key}_it{it}.csv", rram["Pr_int"], delimiter=",", fmt="%d")
        save_mac_r_compare(
            cpu["Pr_int"], rram["Pr_int"],
            out_dir=str(out_dir), tag=f"cpu_vs_rram_{key}_it{it}",
        )
        m = metrics(cpu["Pr_int"], rram["Pr_int"])
        m["sum_rate"] = float(rram["sum_rate"])
        m["slnr"] = float(rram["slnr_score"])
        m["it_time"] = int(it)
        m["prog_cycle"] = PROG_CYCLE
        if nb_h == 8 and nb_w == 4 and it == 48:
            m["role"] = "P0-40 / P1-a"
        block_out["rram"][str(it)] = m
        print(
            f"[{key} it={it}] r={m['pearson_r']:.6f} slope={m['slope']:.6f} "
            f"ratio={m['absmax_ratio']:.4f} wiped={m['big_peak_wiped_to_zero']}"
        )

    summary["blocks"][key] = block_out

(out_dir / "correlation_summary.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
)
print("DONE")
print(json.dumps(summary, indent=2, ensure_ascii=False))
