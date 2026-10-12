"""Read-only full-128-row segmentation sweep at selected it_time."""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, "/root/He-100_Demo")
from He100_sdk.sdk_array_newsystem import SDKArray

BASE = Path("/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming")
WEIGHTS = BASE / "weight_actually/20260910_101825_882097_chip1_endpoint_Nt128_Nc128_W2_c480"
OUT = BASE / "stage2_readout" / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_seg_sweep")
OUT.mkdir(parents=True, exist_ok=False)
shutil.copy2(__file__, OUT / "script.py")


def fit(train_gold, train_y, val_gold, val_y, per_column=False):
    pred = np.zeros_like(val_y, dtype=float)
    if per_column:
        for col in range(train_gold.shape[1]):
            design = np.column_stack((train_y[:, col], np.ones(train_y.shape[0])))
            slope, intercept = np.linalg.lstsq(design, train_gold[:, col], rcond=None)[0]
            pred[:, col] = slope * val_y[:, col] + intercept
    else:
        design = np.column_stack((train_y.ravel(), np.ones(train_y.size)))
        slope, intercept = np.linalg.lstsq(design, train_gold.ravel(), rcond=None)[0]
        pred = slope * val_y + intercept
    denom = max(float(np.sqrt(np.mean(val_gold.astype(float) ** 2))), 1e-12)
    return float(np.sqrt(np.mean((pred - val_gold) ** 2)) / denom)


meta = {"status": "started", "chip_id": 1, "rows": 128, "outputs": 8,
        "seg_h_values": [4, 8, 16, 32], "it_time": 8, "input_peak": 127,
        "vectors": 64, "train": 32, "validation": 32, "repeats": 3,
        "data_type": 7, "expand_mode": 1, "adc_cal_en": 0,
        "seed": 2026091402, "weight_source": str(WEIGHTS), "no_weight_write": True}
(OUT / "metadata.json").write_text(json.dumps(meta, indent=2))
print("OUTPUT_DIR=" + str(OUT), flush=True)
sdk = SDKArray(1, adc_cal_en=0)
rng = np.random.RandomState(meta["seed"])
x = rng.randint(-127, 128, size=(64, 128)).astype(np.int8)
x[0] = 0
np.save(OUT / "input.npy", x)
np.savetxt(OUT / "input.csv", x, fmt="%d", delimiter=",")
reports = []
for role, row0 in (("Fr", 0), ("Fi", 128)):
    target = np.load(WEIGHTS / ("01_target_set/%s_codes64_127_ternary.npy" % role))[:, :8].astype(float)
    rb = np.asarray(sdk.get_weight_int4(addr=[row0, 0, 128, 16], verbose=0), dtype=float)
    effective = (rb[:, 0::2] - rb[:, 1::2]) / 15.0
    gold_target = x.astype(float) @ target
    gold_readback = x.astype(float) @ effective
    role_dir = OUT / role
    role_dir.mkdir()
    np.save(role_dir / "target.npy", target)
    np.save(role_dir / "readback_effective.npy", effective)
    np.save(role_dir / "cpu_target.npy", gold_target)
    np.save(role_dir / "cpu_readback.npy", gold_readback)
    for seg_h in meta["seg_h_values"]:
        accumulated_reads = []
        for repeat in range(meta["repeats"]):
            segments = []
            for start in range(0, 128, seg_h):
                physical = np.asarray(sdk.calculate(
                    x[:, start:start + seg_h], addr=[row0 + start, 0, seg_h, 16],
                    it_time=8, data_type=7, expand_mode=1, ret_mode=0), dtype=np.int64)
                segments.append(physical[:, 0::2] - physical[:, 1::2])
            segments = np.stack(segments)
            np.save(role_dir / ("seg%d_read%d_segments.npy" % (seg_h, repeat + 1)), segments)
            accumulated_reads.append(np.sum(segments, axis=0))
        y = np.mean(accumulated_reads, axis=0)
        tr, va = slice(0, 32), slice(32, 64)
        item = {"role": role, "seg_h": seg_h, "calls_per_vector": 128 // seg_h,
                "target_global_val_nrmse": fit(gold_target[tr], y[tr], gold_target[va], y[va]),
                "target_per_column_val_nrmse": fit(gold_target[tr], y[tr], gold_target[va], y[va], True),
                "readback_global_val_nrmse": fit(gold_readback[tr], y[tr], gold_readback[va], y[va]),
                "readback_per_column_val_nrmse": fit(gold_readback[tr], y[tr], gold_readback[va], y[va], True),
                "repeat_std_digital": float(np.mean(np.std(accumulated_reads, axis=0))),
                "digital_min": int(np.min(accumulated_reads)), "digital_max": int(np.max(accumulated_reads))}
        reports.append(item)
        print(json.dumps(item), flush=True)
        (OUT / "report.json").write_text(json.dumps(reports, indent=2))
meta["status"] = "complete"
meta["cases"] = len(reports)
(OUT / "metadata.json").write_text(json.dumps(meta, indent=2))
