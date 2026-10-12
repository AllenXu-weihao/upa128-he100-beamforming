# -*- coding: utf-8 -*-
"""Exp2 trial 4: group B — freeze it_time=48, sweep nb_h/nb_w."""
from pathlib import Path
import json
import numpy as np
from BF_Memristor import run_simulation, save_mac_r_compare, DEFAULT_CHIP_ID

RUN_ID = "t4_20260819_161738"
IT_STAR = 48  # group A closed: t3 best Pearson r
# B0=2,2 same-batch baseline; B1/B2/B3 per scheme
NB_LIST = ((2, 2), (4, 2), (8, 2), (8, 4))
out_dir = Path(f"/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming/exp2_{RUN_ID}")
out_dir.mkdir(parents=True, exist_ok=True)

summary = {
    "run_id": RUN_ID,
    "purpose": "group B: freeze it_time, sweep nb_h/nb_w vs CPU mac_r accuracy",
    "group_a_closed": True,
    "it_star": IT_STAR,
    "nb_list": [list(p) for p in NB_LIST],
    "frozen": {"it_time_rram": IT_STAR, "nt": 32, "nc": 32, "chip_id": DEFAULT_CHIP_ID, "seed": 1},
    "cases": {},
}

for nb_h, nb_w in NB_LIST:
    key = f"nb{nb_h}_{nb_w}"
    print("=" * 60)
    print(f"CPU nb_h={nb_h} nb_w={nb_w}  [Exp2-{RUN_ID}]")
    print("=" * 60)
    cpu = run_simulation(
        output=f"BF_Memristor_cpu_{key}.png",
        use_hw=False, chip_id=DEFAULT_CHIP_ID, it_time=1,
        nb_h=nb_h, nb_w=nb_w,
        out_dir=str(out_dir), tag=f"cpu_{key}",
    )
    np.save(out_dir / f"mac_r_cpu_{key}.npy", cpu["Pr_int"])
    np.savetxt(out_dir / f"mac_r_cpu_{key}.csv", cpu["Pr_int"], delimiter=",", fmt="%d")

    print("=" * 60)
    print(f"RRAM it_time={IT_STAR} nb_h={nb_h} nb_w={nb_w}")
    print("=" * 60)
    rram = run_simulation(
        output=f"BF_Memristor_rram_{key}_it{IT_STAR}.png",
        use_hw=True, chip_id=DEFAULT_CHIP_ID, it_time=IT_STAR,
        nb_h=nb_h, nb_w=nb_w,
        out_dir=str(out_dir), tag=f"rram_{key}_it{IT_STAR}",
    )
    np.save(out_dir / f"mac_r_rram_{key}_it{IT_STAR}.npy", rram["Pr_int"])
    np.savetxt(out_dir / f"mac_r_rram_{key}_it{IT_STAR}.csv", rram["Pr_int"], delimiter=",", fmt="%d")
    save_mac_r_compare(
        cpu["Pr_int"], rram["Pr_int"],
        out_dir=str(out_dir), tag=f"cpu_vs_rram_{key}_it{IT_STAR}",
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
        n_big = int(np.sum(big))
    else:
        sign_big, wiped, n_big = float("nan"), 0, 0
    diff = b - a
    summary["cases"][key] = {
        "nb_h": nb_h,
        "nb_w": nb_w,
        "scheme_id": { (2,2): "B0", (4,2): "B1", (8,2): "B2", (8,4): "B3" }[(nb_h, nb_w)],
        "cpu_sum_rate": float(cpu["sum_rate"]),
        "cpu_slnr": float(cpu["slnr_score"]),
        "cpu_nonzero": int(np.count_nonzero(cpu["Pr_int"])),
        "cpu_absmax": int(np.max(np.abs(cpu["Pr_int"]))),
        "cpu_n_big_peak": n_big,
        "rram_sum_rate": float(rram["sum_rate"]),
        "rram_slnr": float(rram["slnr_score"]),
        "rram_nonzero": int(np.count_nonzero(rram["Pr_int"])),
        "rram_absmax": int(np.max(np.abs(rram["Pr_int"]))),
        "pearson_r": r,
        "slope": slope,
        "intercept": intercept,
        "max_abs_diff": float(np.max(np.abs(diff))),
        "mae": float(np.mean(np.abs(diff))),
        "big_peak_sign_match": sign_big,
        "big_peak_wiped_to_zero": wiped,
    }
    c = summary["cases"][key]
    print(
        f"[{key}] r={r:.6f} slope={slope:.6f} "
        f"cpu_nz={c['cpu_nonzero']} rram_nz={c['rram_nonzero']} "
        f"big_sign={sign_big} wiped={wiped}"
    )

(out_dir / "correlation_summary.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
)
print("DONE")
print(json.dumps(summary, indent=2, ensure_ascii=False))
