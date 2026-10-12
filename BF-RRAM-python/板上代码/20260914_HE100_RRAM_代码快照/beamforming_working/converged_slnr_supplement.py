"""Reread users missed when SLNR selection was limited to one swap pass."""
import json
import sys
from datetime import datetime
from pathlib import Path
import numpy as np

ROOT = Path("/root/He-100_Demo/Simple_MVM/boshushuxing")
sys.path[:0] = [str(ROOT), "/root/He-100_Demo"]
from adaptive_slnr_refine import complex_metrics, save_array, select, swap_diagnostics
from endpoint_mvm_stage2 import complex_hf_resident64
from He100_sdk.sdk_array_newsystem import SDKArray

src = ROOT / "beamforming/full_pipeline/20260911_041250_256326_endpoint_full128"
run = sorted((ROOT / "beamforming/full_resident_adaptive").iterdir())[-1]
out = run / ("converged_supplement_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
out.mkdir()
hr = np.load(src / "03_mvm/Hr_int8.npy").astype(np.int8)
hi = np.load(src / "03_mvm/Hi_int8.npy").astype(np.int8)
cpu = np.load(src / "03_mvm/cpu_target_full128.npy")
noise = int(json.loads((src / "04_slnr/selection.json").read_text())["noise_int"])
cal = json.loads((src / "00_conditions/metadata.json").read_text())["calibration"]
base0 = np.load(run / "base_samples_codes0_63.npy")
base1 = np.load(run / "base_samples_codes64_127.npy")
refined = np.load(run / "refined_full128.npy")
old_target = set(json.loads((run / "result.json").read_text())["target_users"])
diag = swap_diagnostics(np.rint(np.abs(np.load(run / "baseline_full128.npy")) ** 2).astype(np.int64), noise, 0.25)
new_target = set(diag["target_users"])
missing = np.asarray(sorted(new_target - old_target), dtype=int)
print("CONVERGED_TARGET=%s MISSING=%s" % (sorted(new_target), missing.tolist()), flush=True)
if len(missing):
    array = SDKArray(1, adc_cal_en=0)
    extras = []
    for label, af, ai in (("codes0_63", [0, 0, 128, 128], [128, 0, 128, 128]),
                          ("codes64_127", [256, 0, 128, 128], [384, 0, 128, 128])):
        values = []
        for repeat in range(2):
            print("SUPPLEMENT %s repeat %d/2 users=%s" % (label, repeat + 1, missing.tolist()), flush=True)
            values.append(complex_hf_resident64(
                array, hr[missing], hi[missing], calibration=cal, it_time=8, seg_h=8,
                repeats=1, batch_size=128, addr_fr=af, addr_fi=ai))
        extras.append(np.stack(values))
    save_array(out, "extra_codes0_63", extras[0])
    save_array(out, "extra_codes64_127", extras[1])
    refined[missing, :64] = np.concatenate((base0[:, missing], extras[0]), axis=0).mean(0)
    refined[missing, 64:] = np.concatenate((base1[:, missing], extras[1]), axis=0).mean(0)

power = np.rint(np.abs(refined) ** 2).astype(np.int64)
users, codes, score = select(power, noise)
cpu_power = np.rint(np.abs(cpu) ** 2).astype(np.int64)
cu, cc, cs = select(cpu_power, noise)
pairs = set(zip(cu.tolist(), cc.tolist()))
final_diag = swap_diagnostics(power, noise, 0.25)
result = {
    "converged_target_users": sorted(new_target), "supplemented_users": missing.tolist(),
    "users": users.tolist(), "codes": codes.tolist(), "score": score,
    "cpu_users": cu.tolist(), "cpu_codes": cc.tolist(), "cpu_score": cs,
    "exact_cpu_pair_overlap": len(pairs & set(zip(users.tolist(), codes.tolist()))),
    "metrics": complex_metrics(cpu, refined),
    "nearest_gap": final_diag["nearest_trials"][0]["gap"],
    "selection_converged": final_diag["nearest_trials"][0]["gap"] >= -1e-10,
}
save_array(out, "refined_converged_full128", refined, True)
save_array(out, "refined_converged_power", power, True)
(out / "diagnostic.json").write_text(json.dumps(final_diag, indent=2), encoding="utf-8")
(out / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print("FINAL_RESULT=" + json.dumps(result), flush=True)
