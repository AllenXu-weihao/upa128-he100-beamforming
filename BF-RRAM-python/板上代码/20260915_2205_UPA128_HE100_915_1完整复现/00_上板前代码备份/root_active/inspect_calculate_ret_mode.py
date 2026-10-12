"""Read-only inspection of HE-100 calculate(ret_mode=1)."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, "/root/He-100_Demo")
from He100_sdk.sdk_array_newsystem import SDKArray

out = Path("/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming/stage2_readout/ret_mode_inspection")
out.mkdir(parents=True, exist_ok=True)
sdk = SDKArray(1, adc_cal_en=0)
x = np.asarray([[1, -1, 8, -8, 32, -32, 127, -128]], dtype=np.int8)
report = []
for it_time in (3, 4, 5, 6, 7):
    for ret_mode in (0, 1):
        y = np.asarray(sdk.calculate(
            x, addr=[1, 0, 8, 16], it_time=it_time,
            data_type=7, expand_mode=1, ret_mode=ret_mode))
        np.save(out / ("it%d_ret%d.npy" % (it_time, ret_mode)), y)
        item = {
            "it_time": it_time,
            "ret_mode": ret_mode,
            "shape": list(y.shape),
            "dtype": str(y.dtype),
            "size": int(y.size),
            "min": int(y.min()),
            "max": int(y.max()),
        }
        report.append(item)
        print(json.dumps(item), flush=True)
(out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
