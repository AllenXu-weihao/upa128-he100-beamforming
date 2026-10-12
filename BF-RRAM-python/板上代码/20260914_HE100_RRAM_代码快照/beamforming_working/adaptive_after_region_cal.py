"""Adaptive reread using matched-input, per-region scalar calibration."""
import json
import sys
from datetime import datetime
from pathlib import Path
import numpy as np

ROOT = Path("/root/He-100_Demo/Simple_MVM/boshushuxing")
sys.path[:0] = [str(ROOT), "/root/He-100_Demo"]
from adaptive_slnr_refine import complex_metrics, save_array, select, swap_diagnostics
from endpoint_mvm_stage2 import endpoint_pair_mvm
from He100_sdk.sdk_array_newsystem import SDKArray

ADDR = {"Fr0": [0, 0, 128, 128], "Fi0": [128, 0, 128, 128],
        "Fr1": [256, 0, 128, 128], "Fi1": [384, 0, 128, 128]}

src = ROOT / "beamforming/full_pipeline/20260911_041250_256326_endpoint_full128"
cal_runs = [p for p in (ROOT / "beamforming/region_calibration").iterdir()
            if p.name.endswith("_matched_input_probe")]
cal_run = sorted(cal_runs)[-1]
out = cal_run / ("adaptive_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
out.mkdir()
fits = json.loads((cal_run / "scalar_calibration.json").read_text())
baseline = np.load(cal_run / "region_scalar_full128.npy")
cpu = np.load(src / "03_mvm/cpu_target_full128.npy")
hr = np.load(src / "03_mvm/Hr_int8.npy").astype(np.int8)
hi = np.load(src / "03_mvm/Hi_int8.npy").astype(np.int8)
noise = int(json.loads((src / "04_slnr/selection.json").read_text())["noise_int"])

def cal(raw, key):
    return fits[key]["slope"] * raw + fits[key]["intercept"]

def read_region(array, x, key):
    return endpoint_pair_mvm(array, x, ADDR[key], it_time=8, seg_h=8,
                             repeats=2, batch_size=128, antipodal=True)

power0 = np.rint(np.abs(baseline) ** 2).astype(np.int64)
diag0 = swap_diagnostics(power0, noise, 0.25)
target = np.asarray(diag0["target_users"], dtype=int)
print("ADAPTIVE_TARGET=" + json.dumps(diag0), flush=True)
array = SDKArray(1, adc_cal_en=0)
extra_halves = []
for half in (0, 1):
    fr, fi = "Fr%d" % half, "Fi%d" % half
    print("EXTRA_READ half%d users=%s" % (half, target.tolist()), flush=True)
    hr_fr = read_region(array, hr[target], fr)
    hi_fr = read_region(array, hi[target], fr)
    hr_fi = read_region(array, hr[target], fi)
    hi_fi = read_region(array, hi[target], fi)
    value = cal(hr_fr, fr) - cal(hi_fi, fi) + 1j * (cal(hr_fi, fi) + cal(hi_fr, fr))
    extra_halves.append(value)
    save_array(out, "extra_half%d" % half, value)
extra = np.concatenate(extra_halves, axis=1)
refined = baseline.copy()
refined[target] = (baseline[target] + extra) / 2.0
power1 = np.rint(np.abs(refined) ** 2).astype(np.int64)
diag1 = swap_diagnostics(power1, noise, 0.25)
bu, bc, bs = select(power0, noise)
ru, rc, rs = select(power1, noise)
cu, cc, cs = select(np.rint(np.abs(cpu) ** 2).astype(np.int64), noise)
cpu_pairs = set(zip(cu.tolist(), cc.tolist()))
result = {
    "baseline": {"users": bu.tolist(), "codes": bc.tolist(), "score": bs,
                 "metrics": complex_metrics(cpu, baseline),
                 "exact_cpu_pair_overlap": len(cpu_pairs & set(zip(bu.tolist(), bc.tolist()))),
                 "nearest_gap": diag0["nearest_trials"][0]["gap"]},
    "refined": {"users": ru.tolist(), "codes": rc.tolist(), "score": rs,
                "metrics": complex_metrics(cpu, refined),
                "exact_cpu_pair_overlap": len(cpu_pairs & set(zip(ru.tolist(), rc.tolist()))),
                "nearest_gap": diag1["nearest_trials"][0]["gap"]},
    "cpu": {"users": cu.tolist(), "codes": cc.tolist(), "score": cs},
    "target_users": target.tolist(), "rows_reread": len(target), "rows_total": len(hr),
}
save_array(out, "refined_full128", refined, True)
save_array(out, "refined_power", power1, True)
(out / "baseline_diagnostic.json").write_text(json.dumps(diag0, indent=2), encoding="utf-8")
(out / "refined_diagnostic.json").write_text(json.dumps(diag1, indent=2), encoding="utf-8")
(out / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
(out / "metadata.json").write_text(json.dumps({
    "status": "complete", "calibration_source": str(cal_run),
    "base_effective_repeats": 2, "extra_repeats": 2,
    "target_users": target.tolist(), "completed_at": datetime.now().isoformat()}, indent=2), encoding="utf-8")
print("OUTPUT_DIR=" + str(out), flush=True)
print("FINAL_RESULT=" + json.dumps(result), flush=True)
