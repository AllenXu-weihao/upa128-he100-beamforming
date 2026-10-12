"""Read-only convergence check for saved CPU/RRAM power matrices."""
from pathlib import Path
import json
import numpy as np
from BF_Memristor import slnr_swap_select
from adaptive_slnr_refine import swap_diagnostics

root = Path("/root/He-100_Demo/Simple_MVM/boshushuxing")
src = root / "beamforming/full_pipeline/20260911_041250_256326_endpoint_full128"
out = sorted((root / "beamforming/full_resident_adaptive").iterdir())[-1]
noise = 2848
mats = {
    "cpu": np.rint(np.abs(np.load(src / "03_mvm/cpu_target_full128.npy")) ** 2).astype(np.int64),
    "baseline": np.load(out / "baseline_power.npy"),
    "refined": np.load(out / "refined_power.npy"),
}
report = {}
for name, power in mats.items():
    report[name] = []
    for passes in (0, 1, 2, 3, 4, 8, 16):
        users, codes, score = slnr_swap_select(power, 8, 0.8, noise, passes, 16)
        report[name].append({"passes": passes, "users": users.tolist(),
                             "codes": codes.tolist(), "score": float(score)})
print(json.dumps(report, indent=2))
print("CONVERGED_BASELINE_DIAGNOSTIC")
print(json.dumps(swap_diagnostics(mats["baseline"], noise, 0.25), indent=2))
