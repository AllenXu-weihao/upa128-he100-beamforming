"""Continue matched-calibration rereads until SLNR selection stabilizes."""
import json
import sys
from datetime import datetime
from pathlib import Path
import numpy as np

ROOT = Path("/root/He-100_Demo/Simple_MVM/boshushuxing")
sys.path[:0] = [str(ROOT), "/root/He-100_Demo"]
from BF_Memristor import calc_sum_rate
from adaptive_slnr_refine import complex_metrics, save_array, select, swap_diagnostics
from endpoint_mvm_stage2 import endpoint_pair_mvm
from experiment_reporting import compare_final_selections, write_final_report
from He100_sdk.sdk_array_newsystem import SDKArray

ADDR = {"Fr0": [0, 0, 128, 128], "Fi0": [128, 0, 128, 128],
        "Fr1": [256, 0, 128, 128], "Fi1": [384, 0, 128, 128]}
src = ROOT / "beamforming/full_pipeline/20260911_041250_256326_endpoint_full128"
cal_run = sorted(p for p in (ROOT / "beamforming/region_calibration").iterdir()
                 if p.name.endswith("_matched_input_probe"))[-1]
first_adapt = sorted(cal_run.glob("adaptive_*"))[-1]
out = (ROOT / "beamforming" / "results" / "05_adaptive_stability" /
       (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_adaptive_stability"))
out.mkdir(parents=True, exist_ok=False)
fits = json.loads((cal_run / "scalar_calibration.json").read_text())
baseline = np.load(cal_run / "region_scalar_full128.npy")
first_extra = np.concatenate((np.load(first_adapt / "extra_half0.npy"),
                              np.load(first_adapt / "extra_half1.npy")), axis=1)
first_target = np.asarray(json.loads((first_adapt / "result.json").read_text())["target_users"], dtype=int)
hr = np.load(src / "03_mvm/Hr_int8.npy").astype(np.int8)
hi = np.load(src / "03_mvm/Hi_int8.npy").astype(np.int8)
cpu = np.load(src / "03_mvm/cpu_target_full128.npy")
h_float = np.load(src / "03_mvm/H_float.npy")
fr = np.load(src / "01_weights/Fr_ternary_full.npy")
fi = np.load(src / "01_weights/Fi_ternary_full.npy")
noise = int(json.loads((src / "04_slnr/selection.json").read_text())["noise_int"])

def cal(raw, key):
    return fits[key]["slope"] * raw + fits[key]["intercept"]

def read_region(array, x, key):
    return endpoint_pair_mvm(array, x, ADDR[key], it_time=8, seg_h=8,
                             repeats=2, batch_size=128, antipodal=True)

def read_full(array, users, round_no):
    halves = []
    for half in (0, 1):
        fr, fi = "Fr%d" % half, "Fi%d" % half
        print("ROUND %d half%d users=%s" % (round_no, half, users.tolist()), flush=True)
        hr_fr = read_region(array, hr[users], fr)
        hi_fr = read_region(array, hi[users], fr)
        hr_fi = read_region(array, hr[users], fi)
        hi_fi = read_region(array, hi[users], fi)
        halves.append(cal(hr_fr, fr) - cal(hi_fi, fi) +
                      1j * (cal(hr_fi, fi) + cal(hi_fr, fr)))
    return np.concatenate(halves, axis=1)

# Each stored estimate is a mean of two physical repetitions.
total = baseline * 2.0
counts = np.full(len(hr), 2, dtype=int)
total[first_target] += first_extra * 2.0
counts[first_target] += 2
current = total / counts[:, None]
u0, c0, _ = select(np.rint(np.abs(current) ** 2).astype(np.int64), noise)
previous = (u0.tolist(), c0.tolist())
stable_rounds = 0
trajectory = []
array = SDKArray(1, adc_cal_en=0)
for round_no in range(1, 4):
    diag_before = swap_diagnostics(np.rint(np.abs(current) ** 2).astype(np.int64), noise, 0.25)
    active = np.asarray(diag_before["target_users"], dtype=int)
    extra = read_full(array, active, round_no)
    save_array(out, "round%d_extra" % round_no, extra)
    total[active] += extra * 2.0
    counts[active] += 2
    current = total / counts[:, None]
    power = np.rint(np.abs(current) ** 2).astype(np.int64)
    diag_after = swap_diagnostics(power, noise, 0.25)
    users, codes, score = select(power, noise)
    state = (users.tolist(), codes.tolist())
    stable_rounds = stable_rounds + 1 if state == previous else 0
    nearest_gap = diag_after["nearest_trials"][0]["gap"]
    trajectory.append({"round": round_no, "active_users": active.tolist(),
                       "users": users.tolist(), "codes": codes.tolist(),
                       "score": score, "nearest_gap": nearest_gap,
                       "stable_rounds": stable_rounds, "counts": counts.tolist()})
    print("ROUND_RESULT=" + json.dumps(trajectory[-1]), flush=True)
    previous = state
    if stable_rounds >= 2 and nearest_gap >= 0.25:
        break

power = np.rint(np.abs(current) ** 2).astype(np.int64)
users, codes, score = select(power, noise)
cu, cc, cs = select(np.rint(np.abs(cpu) ** 2).astype(np.int64), noise)
cpu_pairs = set(zip(cu.tolist(), cc.tolist()))
final_diag = swap_diagnostics(power, noise, 0.25)
p_stream_w = 10 ** ((30 - 30) / 10) / 8
noise_w = 10 ** (((-174 + 10 * np.log10(20e6) + 9) - 30) / 10)
final_comparison = compare_final_selections(
    calc_sum_rate, h_float, fr, fi, cu, cc, users, codes,
    noise_w, p_stream_w, 5.0)
result = {"users": users.tolist(), "codes": codes.tolist(), "score": score,
          "cpu_users": cu.tolist(), "cpu_codes": cc.tolist(), "cpu_score": cs,
          "exact_cpu_pair_overlap": len(cpu_pairs & set(zip(users.tolist(), codes.tolist()))),
          "metrics": complex_metrics(cpu, current),
          "nearest_gap": final_diag["nearest_trials"][0]["gap"],
          "selection_converged": final_diag["nearest_trials"][0]["gap"] >= -1e-10,
          "stopping_condition_met": stable_rounds >= 2 and final_diag["nearest_trials"][0]["gap"] >= 0.25,
          "physical_repeat_counts_per_user": counts.tolist(), "trajectory": trajectory,
          "final_comparison": final_comparison}
save_array(out, "final_full128", current, True)
save_array(out, "final_power", power, True)
(out / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
write_final_report(out, final_comparison)
(out / "metadata.json").write_text(json.dumps({
    "status": "complete", "maximum_additional_rounds": 3,
    "repetitions_per_round": 2, "required_stable_rounds": 2,
    "required_nearest_gap": 0.25, "sum_rate_tolerance_pct": 5.0,
    "source_full_pipeline": str(src), "source_calibration": str(cal_run),
    "completed_at": datetime.now().isoformat()}, indent=2), encoding="utf-8")
print("OUTPUT_DIR=" + str(out), flush=True)
print("FINAL_RESULT=" + json.dumps(result), flush=True)
