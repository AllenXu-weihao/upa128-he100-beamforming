# -*- coding: utf-8 -*-
from pathlib import Path
import json
import numpy as np
from BF_Memristor import run_simulation, save_mac_r_compare, DEFAULT_CHIP_ID

out_dir = Path("/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming/exp2_20260818_165536")
out_dir.mkdir(parents=True, exist_ok=True)

print("=" * 60)
print("CPU (no it_time scale)")
print("=" * 60)
cpu = run_simulation(
    output="BF_Memristor_cpu.png",
    use_hw=False, chip_id=DEFAULT_CHIP_ID, it_time=1,
    out_dir=str(out_dir), tag="cpu",
)
np.save(out_dir / "mac_r_cpu.npy", cpu["Pr_int"])
np.savetxt(out_dir / "mac_r_cpu.csv", cpu["Pr_int"], delimiter=",", fmt="%d")

summary = {
    "cpu_sum_rate": float(cpu["sum_rate"]),
    "cpu_slnr": float(cpu["slnr_score"]),
    "cpu_mac_shape": list(np.asarray(cpu["Pr_int"]).shape),
    "cpu_mac_nonzero": int(np.count_nonzero(cpu["Pr_int"])),
    "rram": {},
}

for it in (10, 14):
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
    diff = b - a
    summary["rram"][str(it)] = {
        "sum_rate": float(rram["sum_rate"]),
        "slnr": float(rram["slnr_score"]),
        "nonzero": int(np.count_nonzero(rram["Pr_int"])),
        "pearson_r": r,
        "slope": slope,
        "intercept": intercept,
        "max_abs_diff": float(np.max(np.abs(diff))),
        "mae": float(np.mean(np.abs(diff))),
    }
    print(f"[it={it}] pearson_r={r:.6f} slope={slope:.6f} nonzero={summary['rram'][str(it)]['nonzero']}")

(out_dir / "correlation_summary.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
)
print("DONE")
print(json.dumps(summary, indent=2, ensure_ascii=False))
