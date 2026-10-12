"""Read-only raw ADC rail statistics using calculate(ret_mode=1)."""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, "/root/He-100_Demo")
from He100_sdk.sdk_array_newsystem import SDKArray

BASE = Path("/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming")
INPUT_RUN = BASE / "stage2_readout/20260911_034405_468433_seg_sweep"
OUT = BASE / "stage2_readout" / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_adc_rails")
OUT.mkdir(parents=True, exist_ok=False)
shutil.copy2(__file__, OUT / "script.py")
x_all = np.load(INPUT_RUN / "input.npy")[:16]
sdk = SDKArray(1, adc_cal_en=0)
meta = {"status": "started", "source_input": str(INPUT_RUN / "input.npy"),
        "vectors": 16, "it_times": [5, 8], "seg_h_values": [4, 8, 16, 32],
        "adc_negative_rail_rule": "raw <= -8", "adc_positive_rail_rule": "raw >= 7",
        "ret_mode": 1, "data_type": 7, "expand_mode": 1, "no_weight_write": True}
(OUT / "metadata.json").write_text(json.dumps(meta, indent=2))
reports = []
for role, row0 in (("Fr", 0), ("Fi", 128)):
    for seg_h in meta["seg_h_values"]:
        for it_time in meta["it_times"]:
            arrays = []
            for start in range(0, 128, seg_h):
                raw = np.asarray(sdk.calculate(
                    x_all[:, start:start + seg_h], addr=[row0 + start, 0, seg_h, 16],
                    it_time=it_time, data_type=7, expand_mode=1, ret_mode=1), dtype=np.int32)
                arrays.append(raw)
            flat = np.concatenate([v.ravel() for v in arrays])
            np.save(OUT / ("%s_seg%d_it%d.npy" % (role, seg_h, it_time)),
                    np.asarray(arrays, dtype=object), allow_pickle=True)
            neg = int(np.count_nonzero(flat <= -8))
            pos = int(np.count_nonzero(flat >= 7))
            item = {"role": role, "seg_h": seg_h, "it_time": it_time,
                    "samples": int(flat.size), "min": int(flat.min()), "max": int(flat.max()),
                    "negative_rail": neg, "positive_rail": pos,
                    "rail_rate": float((neg + pos) / flat.size),
                    "zero_rate": float(np.mean(flat == 0))}
            reports.append(item)
            print(json.dumps(item), flush=True)
            (OUT / "report.json").write_text(json.dumps(reports, indent=2))
meta["status"] = "complete"
meta["cases"] = len(reports)
(OUT / "metadata.json").write_text(json.dumps(meta, indent=2))
print("OUTPUT_DIR=" + str(OUT))
