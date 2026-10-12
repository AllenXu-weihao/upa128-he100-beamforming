"""Read-only integration-time sweep with held-out CPU validation."""
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, "/root/He-100_Demo")
from He100_sdk.sdk_array_newsystem import SDKArray

BASE = Path("/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming")
WEIGHT_RUN = BASE / "weight_actually/20260910_101825_882097_chip1_endpoint_Nt128_Nc128_W2_c480"
OUT = BASE / "stage2_readout" / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_it_sweep")
OUT.mkdir(parents=True, exist_ok=False)
shutil.copy2(__file__, OUT / "script.py")


def fit_global(train_gold, train_y, val_gold, val_y):
    a = np.column_stack((train_y.ravel(), np.ones(train_y.size)))
    slope, intercept = np.linalg.lstsq(a, train_gold.ravel(), rcond=None)[0]
    pred = slope * val_y + intercept
    denom = max(float(np.sqrt(np.mean(val_gold.astype(float) ** 2))), 1e-12)
    return float(slope), float(intercept), float(np.sqrt(np.mean((pred - val_gold) ** 2)) / denom)


def fit_per_column(train_gold, train_y, val_gold, val_y):
    pred = np.zeros_like(val_y, dtype=float)
    slopes = []
    intercepts = []
    for col in range(train_gold.shape[1]):
        a = np.column_stack((train_y[:, col], np.ones(train_y.shape[0])))
        slope, intercept = np.linalg.lstsq(a, train_gold[:, col], rcond=None)[0]
        pred[:, col] = slope * val_y[:, col] + intercept
        slopes.append(float(slope))
        intercepts.append(float(intercept))
    denom = max(float(np.sqrt(np.mean(val_gold.astype(float) ** 2))), 1e-12)
    return slopes, intercepts, float(np.sqrt(np.mean((pred - val_gold) ** 2)) / denom)


meta = {
    "status": "started", "chip_id": 1, "row_offset": 1, "rows": 8,
    "logical_outputs": 8, "it_times": list(range(2, 9)),
    "input_peaks": [8, 16, 32, 64, 127], "train": 32, "validation": 32,
    "repeats": 3, "data_type": 7, "expand_mode": 1, "ret_mode": 0,
    "adc_cal_en": 0, "seed": 20260914,
    "weight_source": str(WEIGHT_RUN),
    "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    "note": "calculate output is accumulated digital output; this test does not claim amperes or raw ADC codes",
}
def save_meta():
    (OUT / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
save_meta()
print("OUTPUT_DIR=" + str(OUT), flush=True)

sdk = SDKArray(1, adc_cal_en=0)
rng = np.random.RandomState(meta["seed"])
reports = []
for role, row0 in (("Fr", 0), ("Fi", 128)):
    target_all = np.load(WEIGHT_RUN / ("01_target_set/%s_codes64_127_ternary.npy" % role)).astype(np.float64)
    target = target_all[1:9, :8]
    readback = np.asarray(sdk.get_weight_int4(addr=[row0 + 1, 0, 8, 16], acc_times=1, verbose=0), dtype=np.float64)
    effective = (readback[:, 0::2] - readback[:, 1::2]) / 15.0
    role_dir = OUT / role
    role_dir.mkdir()
    np.save(role_dir / "target_ternary.npy", target)
    np.save(role_dir / "readback_endpoint.npy", readback)
    np.save(role_dir / "readback_effective.npy", effective)
    for peak in meta["input_peaks"]:
        x = rng.randint(-peak, peak + 1, size=(64, 8)).astype(np.int8)
        x[0] = 0
        x[1] = peak
        x[2] = -peak
        gold_target = x.astype(np.float64) @ target
        gold_readback = x.astype(np.float64) @ effective
        case_dir = role_dir / ("peak%d" % peak)
        case_dir.mkdir()
        np.save(case_dir / "input.npy", x)
        np.savetxt(case_dir / "input.csv", x, fmt="%d", delimiter=",")
        np.save(case_dir / "cpu_target_ternary.npy", gold_target)
        np.save(case_dir / "cpu_readback_weight.npy", gold_readback)
        for it_time in meta["it_times"]:
            repetitions = []
            for repeat in range(meta["repeats"]):
                physical = np.asarray(sdk.calculate(
                    x, addr=[row0 + 1, 0, 8, 16], it_time=it_time,
                    data_type=7, expand_mode=1, ret_mode=0), dtype=np.int64)
                diff = physical[:, 0::2] - physical[:, 1::2]
                repetitions.append(diff)
                np.save(case_dir / ("it%d_diff_read%d.npy" % (it_time, repeat + 1)), diff)
            mean_y = np.mean(repetitions, axis=0)
            train = slice(0, 32)
            val = slice(32, 64)
            slope, intercept, target_nrmse = fit_global(
                gold_target[train], mean_y[train], gold_target[val], mean_y[val])
            _, _, readback_nrmse = fit_global(
                gold_readback[train], mean_y[train], gold_readback[val], mean_y[val])
            col_slopes, col_intercepts, target_col_nrmse = fit_per_column(
                gold_target[train], mean_y[train], gold_target[val], mean_y[val])
            _, _, readback_col_nrmse = fit_per_column(
                gold_readback[train], mean_y[train], gold_readback[val], mean_y[val])
            item = {
                "role": role, "peak": peak, "it_time": it_time,
                "digital_to_cpu_slope": slope, "digital_to_cpu_intercept": intercept,
                "target_global_val_nrmse": target_nrmse,
                "readback_global_val_nrmse": readback_nrmse,
                "target_per_column_val_nrmse": target_col_nrmse,
                "readback_per_column_val_nrmse": readback_col_nrmse,
                "repeat_std_digital": float(np.mean(np.std(repetitions, axis=0))),
                "zero_input_max_digital": float(np.max(np.abs(mean_y[0]))),
                "digital_min": int(np.min(repetitions)), "digital_max": int(np.max(repetitions)),
                "per_column_slopes": col_slopes, "per_column_intercepts": col_intercepts,
            }
            reports.append(item)
            print(json.dumps({k: v for k, v in item.items() if not k.startswith("per_column_")}), flush=True)
            (OUT / "report.json").write_text(json.dumps(reports, indent=2), encoding="utf-8")
meta["status"] = "complete"
meta["cases"] = len(reports)
save_meta()
