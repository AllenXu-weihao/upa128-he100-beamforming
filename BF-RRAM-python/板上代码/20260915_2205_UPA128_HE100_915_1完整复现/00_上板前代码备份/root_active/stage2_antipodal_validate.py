"""Read-only complex HF validation using antipodal input cancellation."""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
import numpy as np

sys.path.insert(0, "/root/He-100_Demo")
from He100_sdk.sdk_array_newsystem import SDKArray

BASE = Path("/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming")
SOURCE = BASE / "stage2_readout/20260911_035227_307656_complex64"
OUT = BASE / "stage2_readout" / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_antipodal")
OUT.mkdir(parents=True, exist_ok=False)
shutil.copy2(__file__, OUT / "script.py")
Hr = np.load(SOURCE / "Hr_int8.npy").astype(np.int8)
Hi = np.load(SOURCE / "Hi_int8.npy").astype(np.int8)
assert Hr.min() >= -127 and Hi.min() >= -127
cpu_target = np.load(SOURCE / "cpu_target.npy")
cpu_readback = np.load(SOURCE / "cpu_readback_weight.npy")
sdk = SDKArray(1, adc_cal_en=0)
meta = {"status": "started", "source": str(SOURCE), "method": "(Y(x)-Y(-x))/2",
        "seg_h": 8, "it_time": 8, "repeats": 3, "no_weight_write": True}
(OUT / "metadata.json").write_text(json.dumps(meta, indent=2))


def fit_complex(reference, hardware):
    tr, va = slice(0, 32), slice(32, 64)
    estimate = np.zeros_like(hardware[va], dtype=complex)
    params = {}
    for label, ref_axis, hw_axis in (("real", reference.real, hardware.real),
                                      ("imag", reference.imag, hardware.imag)):
        design = np.column_stack((hw_axis[tr].ravel(), np.ones(hw_axis[tr].size)))
        slope, intercept = np.linalg.lstsq(design, ref_axis[tr].ravel(), rcond=None)[0]
        value = slope * hw_axis[va] + intercept
        if label == "real": estimate.real = value
        else: estimate.imag = value
        params[label] = {"slope": float(slope), "intercept": float(intercept)}
    ref = reference[va]
    nrmse = float(np.sqrt(np.mean(np.abs(estimate-ref)**2) / np.mean(np.abs(ref)**2)))
    corr = float(abs(np.vdot(ref.ravel()-ref.mean(), estimate.ravel()-estimate.mean())) /
                 (np.linalg.norm(ref.ravel()-ref.mean()) * np.linalg.norm(estimate.ravel()-estimate.mean())))
    pref, pest = np.abs(ref)**2, np.abs(estimate)**2
    return {"complex_nrmse": nrmse, "complex_correlation": corr,
            "power_correlation": float(np.corrcoef(pref.ravel(), pest.ravel())[0,1]),
            "top1_code_agreement": float(np.mean(np.argmax(pref,axis=1)==np.argmax(pest,axis=1))),
            "calibration": params}, estimate


hardware = []
for repeat in range(3):
    products = []
    for x, row0 in ((Hr, 0), (Hi, 128), (Hr, 128), (Hi, 0)):
        acc = np.zeros((64, 64), dtype=float)
        for start in range(0, 128, 8):
            part = x[:, start:start+8]
            yp = np.asarray(sdk.calculate(part, addr=[row0+start,0,8,128],
                it_time=8, data_type=7, expand_mode=1, ret_mode=0), dtype=float)
            yn = np.asarray(sdk.calculate(-part, addr=[row0+start,0,8,128],
                it_time=8, data_type=7, expand_mode=1, ret_mode=0), dtype=float)
            yp = yp[:,0::2] - yp[:,1::2]
            yn = yn[:,0::2] - yn[:,1::2]
            acc += (yp - yn) / 2.0
        products.append(acc)
    hw = products[0]-products[1] + 1j*(products[2]+products[3])
    hardware.append(hw)
    np.save(OUT / ("hardware_antipodal_repeat%d.npy" % (repeat+1)), hw)
mean_hw = np.mean(hardware, axis=0)
target_report, target_est = fit_complex(cpu_target, mean_hw)
readback_report, readback_est = fit_complex(cpu_readback, mean_hw)
report = {"hardware_to_target_global": target_report,
          "hardware_to_readback_global": readback_report,
          "repeat_mean_abs_std_digital": float(np.mean(np.std(hardware, axis=0)))}
np.save(OUT / "validation_target_estimate.npy", target_est)
np.save(OUT / "validation_readback_estimate.npy", readback_est)
(OUT / "report.json").write_text(json.dumps(report, indent=2))
meta["status"] = "complete"
(OUT / "metadata.json").write_text(json.dumps(meta, indent=2))
print(json.dumps(report, indent=2), flush=True)
