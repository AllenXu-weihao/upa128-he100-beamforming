"""One final reread round to confirm two consecutive stable SLNR decisions."""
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
cal_run = sorted(p for p in (ROOT / "beamforming/region_calibration").iterdir()
                 if p.name.endswith("_matched_input_probe"))[-1]
stable_run = sorted(cal_run.glob("adaptive_stability_*"))[-1]
fits = json.loads((cal_run / "scalar_calibration.json").read_text())
prior = json.loads((stable_run / "result.json").read_text())
current = np.load(stable_run / "final_full128.npy")
counts = np.asarray(prior["physical_repeat_counts_per_user"], dtype=int)
hr = np.load(src / "03_mvm/Hr_int8.npy").astype(np.int8)
hi = np.load(src / "03_mvm/Hi_int8.npy").astype(np.int8)
cpu = np.load(src / "03_mvm/cpu_target_full128.npy")
noise = int(json.loads((src / "04_slnr/selection.json").read_text())["noise_int"])

def cal(raw, key): return fits[key]["slope"] * raw + fits[key]["intercept"]
def rr(array, x, key):
    return endpoint_pair_mvm(array, x, ADDR[key], it_time=8, seg_h=8,
                             repeats=2, batch_size=128, antipodal=True)

diag0 = swap_diagnostics(np.rint(np.abs(current) ** 2).astype(np.int64), noise, 0.25)
active = np.asarray(diag0["target_users"], dtype=int)
array = SDKArray(1, adc_cal_en=0)
halves = []
for half in (0, 1):
    fr, fi = "Fr%d" % half, "Fi%d" % half
    print("CONFIRM half%d users=%s" % (half, active.tolist()), flush=True)
    halves.append(cal(rr(array, hr[active], fr), fr) - cal(rr(array, hi[active], fi), fi) +
                  1j * (cal(rr(array, hr[active], fi), fi) + cal(rr(array, hi[active], fr), fr)))
extra = np.concatenate(halves, axis=1)
current[active] = (current[active] * counts[active, None] + extra * 2.0) / (counts[active, None] + 2)
counts[active] += 2
power = np.rint(np.abs(current) ** 2).astype(np.int64)
users, codes, score = select(power, noise)
diag1 = swap_diagnostics(power, noise, 0.25)
cu, cc, cs = select(np.rint(np.abs(cpu) ** 2).astype(np.int64), noise)
same_as_prior = users.tolist() == prior["users"] and codes.tolist() == prior["codes"]
cpu_pairs = set(zip(cu.tolist(), cc.tolist()))
result = {"users": users.tolist(), "codes": codes.tolist(), "score": score,
          "same_as_previous_round": same_as_prior,
          "two_consecutive_stable_rounds": same_as_prior,
          "nearest_gap": diag1["nearest_trials"][0]["gap"],
          "gap_requirement_met": diag1["nearest_trials"][0]["gap"] >= 0.25,
          "exact_cpu_pair_overlap": len(cpu_pairs & set(zip(users.tolist(), codes.tolist()))),
          "metrics": complex_metrics(cpu, current),
          "physical_repeat_counts_per_user": counts.tolist(),
          "active_users": active.tolist(), "cpu_users": cu.tolist(), "cpu_codes": cc.tolist(),
          "completed_at": datetime.now().isoformat()}
out = stable_run / "final_confirmation"
out.mkdir(exist_ok=True)
save_array(out, "extra", extra)
save_array(out, "final_full128", current, True)
save_array(out, "final_power", power, True)
(out / "diagnostic.json").write_text(json.dumps(diag1, indent=2), encoding="utf-8")
(out / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print("FINAL_RESULT=" + json.dumps(result), flush=True)
