"""Read-only extension of the saved stage2 sweep to it_time 9..12."""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, "/root/He-100_Demo")
from He100_sdk.sdk_array_newsystem import SDKArray

BASE = Path("/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming")
SOURCE = BASE / "stage2_readout/20260911_033903_657629_it_sweep"
OUT = BASE / "stage2_readout" / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_it9_12")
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


meta = {"status": "started", "source": str(SOURCE), "it_times": [9, 10, 11, 12],
        "peaks": [32, 64, 127], "repeats": 3, "no_weight_write": True}
(OUT / "metadata.json").write_text(json.dumps(meta, indent=2))
sdk = SDKArray(1, adc_cal_en=0)
reports = []
for role, row0 in (("Fr", 0), ("Fi", 128)):
    source_role = SOURCE / role
    readback = np.load(source_role / "readback_endpoint.npy").astype(float)
    effective = (readback[:, 0::2] - readback[:, 1::2]) / 15.0
    for peak in meta["peaks"]:
        source_case = source_role / ("peak%d" % peak)
        x = np.load(source_case / "input.npy")
        target_gold = np.load(source_case / "cpu_target_ternary.npy")
        readback_gold = x.astype(float) @ effective
        out_case = OUT / role / ("peak%d" % peak)
        out_case.mkdir(parents=True)
        for it_time in meta["it_times"]:
            reads = []
            for repeat in range(3):
                physical = np.asarray(sdk.calculate(
                    x, addr=[row0 + 1, 0, 8, 16], it_time=it_time,
                    data_type=7, expand_mode=1, ret_mode=0), dtype=np.int64)
                diff = physical[:, 0::2] - physical[:, 1::2]
                reads.append(diff)
                np.save(out_case / ("it%d_diff_read%d.npy" % (it_time, repeat + 1)), diff)
            y = np.mean(reads, axis=0)
            tr, va = slice(0, 32), slice(32, 64)
            item = {"role": role, "peak": peak, "it_time": it_time,
                    "target_global_val_nrmse": fit(target_gold[tr], y[tr], target_gold[va], y[va]),
                    "target_per_column_val_nrmse": fit(target_gold[tr], y[tr], target_gold[va], y[va], True),
                    "readback_global_val_nrmse": fit(readback_gold[tr], y[tr], readback_gold[va], y[va]),
                    "readback_per_column_val_nrmse": fit(readback_gold[tr], y[tr], readback_gold[va], y[va], True),
                    "repeat_std_digital": float(np.mean(np.std(reads, axis=0))),
                    "digital_min": int(np.min(reads)), "digital_max": int(np.max(reads))}
            reports.append(item)
            print(json.dumps(item), flush=True)
            (OUT / "report.json").write_text(json.dumps(reports, indent=2))
meta["status"] = "complete"
meta["cases"] = len(reports)
(OUT / "metadata.json").write_text(json.dumps(meta, indent=2))
print("OUTPUT_DIR=" + str(OUT))
