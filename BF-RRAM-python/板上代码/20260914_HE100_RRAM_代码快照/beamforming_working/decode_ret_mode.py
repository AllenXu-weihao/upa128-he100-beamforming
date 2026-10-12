"""Determine the exact bit-plane reconstruction used by ret_mode=0."""
import json
from pathlib import Path

import numpy as np

root = Path("/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming/stage2_readout/ret_mode_inspection")
weights = {
    "lsb_to_sign": np.asarray([1, 2, 4, 8, 16, 32, 64, -128]),
    "sign_to_lsb": np.asarray([-128, 64, 32, 16, 8, 4, 2, 1]),
    "unsigned_lsb": np.asarray([1, 2, 4, 8, 16, 32, 64, 128]),
    "unsigned_msb": np.asarray([128, 64, 32, 16, 8, 4, 2, 1]),
}
report = []
for it_time in (3, 4, 5, 6, 7):
    accumulated = np.load(root / ("it%d_ret0.npy" % it_time)).reshape(-1)
    raw = np.load(root / ("it%d_ret1.npy" % it_time))
    item = {"it_time": it_time}
    for name, bit_weights in weights.items():
        reconstructed = bit_weights @ raw
        item[name + "_max_abs_difference"] = int(np.max(np.abs(reconstructed - accumulated)))
        item[name + "_exact"] = bool(np.array_equal(reconstructed, accumulated))
    report.append(item)
    print(json.dumps(item), flush=True)
(root / "decode_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
