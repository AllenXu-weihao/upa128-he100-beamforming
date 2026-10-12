# -*- coding: utf-8 -*-
"""Exp2 trial 3: extend it_time above 20 (group A continued)."""
from pathlib import Path
import json
import numpy as np
from BF_Memristor import run_simulation, save_mac_r_compare, DEFAULT_CHIP_ID

# Bridge from t2 peak (20); climb toward SDK common max (63).
IT_LIST = (20, 24, 28, 32, 40, 48, 56, 63)
RUN_ID = "t3_20260819_160651"
out_dir = Path(f"/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming/exp2_{RUN_ID}")
out_dir.mkdir(parents=True, exist_ok=True)

print("=" * 60)
print(f"CPU (no it_time scale)  [Exp2-{RUN_ID}]")
print("=" * 60)
cpu = run_simulation(
    output="BF_Memristor_cpu.png",
    use_hw=False, chip_id=DEFAULT_CHIP_ID, it_time=1,
    out_dir=str(out_dir), tag="cpu",
)
np.save(out_dir / "mac_r_cpu.npy", cpu["Pr_int"])
np.savetxt(out_dir / "mac_r_cpu.csv", cpu["Pr_int"], delimiter=",", fmt="%d")

summary = {
    "run_id": RUN_ID,
    "purpose": "group A extend it_time above 20 vs CPU mac_r accuracy",
    "it_list": list(IT_LIST),
    "frozen": {"nb_h": 2, "nb_w": 2, "nt": 32, "nc": 32, "chip_id": DEFAULT_CHIP_ID, "seed": 1},
    "cpu_sum_rate": float(cpu["sum_rate"]),
    "cpu_slnr": float(cpu["slnr_score"]),
    "cpu_mac_shape": list(np.asarray(cpu["Pr_int"]).shape),
    "cpu_mac_nonzero": int(np.count_nonzero(cpu["Pr_int"])),
    "rram": {},
}

for it in IT_LIST:
    print("=" * 60)
    print(f"RRAM it_time={it}, chip_id={DEFAULT_CHIP_ID}")
    print("=" * 60)
    rram = run_simulation(
        output=f"BF_Memristor_rram_it{it}.png",
        use_hw=True, chip_id=DEFAULT_CHIP_ID, it_time=it,
        out_dir=str(out_dir), tag=f"rram_it{it}",
    )
    np.save(out_dir / f"mac_r_rram_it{it}.npy", rram["Pr_int"])
    np.savetxt(out_dir / f"mac_r_rram_it{it}.csv", rram["Pr_int"], delimiter=",", fmt="%d")
    save_mac_r_compare(
        cpu["Pr_int"], rram["Pr_int"],
        out_dir=str(out_dir), tag=f"cpu_vs_rram_it{it}",
    )
    a = np.asarray(cpu["Pr_int"], dtype=np.float64).ravel()
    b = np.asarray(rram["Pr_int"], dtype=np.float64).ravel()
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
    else:
        sign_big, wiped = float("nan"), 0
    diff = b - a
    summary["rram"][str(it)] = {
        "sum_rate": float(rram["sum_rate"]),
        "slnr": float(rram["slnr_score"]),
        "nonzero": int(np.count_nonzero(rram["Pr_int"])),
        "absmax": int(np.max(np.abs(rram["Pr_int"]))),
        "pearson_r": r,
        "slope": slope,
        "intercept": intercept,
        "max_abs_diff": float(np.max(np.abs(diff))),
        "mae": float(np.mean(np.abs(diff))),
        "big_peak_sign_match": sign_big,
        "big_peak_wiped_to_zero": wiped,
    }
    print(
        f"[it={it}] r={r:.6f} slope={slope:.6f} nonzero={summary['rram'][str(it)]['nonzero']} "
        f"absmax={summary['rram'][str(it)]['absmax']} big_sign={sign_big} wiped={wiped}"
    )

(out_dir / "correlation_summary.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
)
print("DONE")
print(json.dumps(summary, indent=2, ensure_ascii=False))
