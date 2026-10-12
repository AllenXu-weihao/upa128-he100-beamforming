"""Read-only held-out validation of complex HF for resident 64 codewords."""
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path("/root/He-100_Demo/Simple_MVM/boshushuxing")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, "/root/He-100_Demo")
from BF_Memristor import quantize_complex, umi_sc_channel
from He100_sdk.sdk_array_newsystem import SDKArray

BASE = ROOT / "beamforming"
WEIGHTS = BASE / "weight_actually/20260910_101825_882097_chip1_endpoint_Nt128_Nc128_W2_c480"
OUT = BASE / "stage2_readout" / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_complex64")
OUT.mkdir(parents=True, exist_ok=False)
shutil.copy2(__file__, OUT / "script.py")


def fit_axis(cpu_train, hw_train, hw_val, per_column):
    pred = np.zeros_like(hw_val, dtype=float)
    slopes, intercepts = [], []
    if per_column:
        for col in range(cpu_train.shape[1]):
            design = np.column_stack((hw_train[:, col], np.ones(hw_train.shape[0])))
            slope, intercept = np.linalg.lstsq(design, cpu_train[:, col], rcond=None)[0]
            pred[:, col] = slope * hw_val[:, col] + intercept
            slopes.append(float(slope)); intercepts.append(float(intercept))
    else:
        design = np.column_stack((hw_train.ravel(), np.ones(hw_train.size)))
        slope, intercept = np.linalg.lstsq(design, cpu_train.ravel(), rcond=None)[0]
        pred = slope * hw_val + intercept
        slopes.append(float(slope)); intercepts.append(float(intercept))
    return pred, slopes, intercepts


def complex_metrics(reference, estimate):
    error = estimate - reference
    denom = max(float(np.mean(np.abs(reference) ** 2)), 1e-12)
    nrmse = float(np.sqrt(np.mean(np.abs(error) ** 2) / denom))
    ref0, est0 = reference.ravel(), estimate.ravel()
    corr = float(abs(np.vdot(ref0 - ref0.mean(), est0 - est0.mean())) /
                 max(np.linalg.norm(ref0 - ref0.mean()) * np.linalg.norm(est0 - est0.mean()), 1e-12))
    p_ref, p_est = np.abs(reference) ** 2, np.abs(estimate) ** 2
    top1 = float(np.mean(np.argmax(p_ref, axis=1) == np.argmax(p_est, axis=1)))
    pcorr = float(np.corrcoef(p_ref.ravel(), p_est.ravel())[0, 1])
    return {"complex_nrmse": nrmse, "complex_correlation": corr,
            "power_correlation": pcorr, "top1_code_agreement": top1}


meta = {"status": "started", "chip_id": 1, "users": 64, "train_users": 32,
        "validation_users": 32, "Nt": 128, "resident_codewords": [64, 127],
        "seg_h": 8, "it_time": 8, "repeats": 3, "data_type": 7,
        "expand_mode": 1, "adc_cal_en": 0, "channel_seed": 2026091403,
        "weight_source": str(WEIGHTS), "no_weight_write": True,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(OUT / "metadata.json").write_text(json.dumps(meta, indent=2))
print("OUTPUT_DIR=" + str(OUT), flush=True)

cfg = dict(h_bs=10, h_ut=1.5, d_min=10, d_max=250, sector_deg=120, l_min=1, l_max=8)
rng = np.random.default_rng(meta["channel_seed"])
H, channel = umi_sc_channel(64, 128, 3.5e9, cfg, rng)
Hq = quantize_complex(H, 8)
Hr, Hi = Hq["real"].astype(np.int8), Hq["imag"].astype(np.int8)
Fr = np.load(WEIGHTS / "01_target_set/Fr_codes64_127_ternary.npy").astype(float)
Fi = np.load(WEIGHTS / "01_target_set/Fi_codes64_127_ternary.npy").astype(float)
sdk = SDKArray(1, adc_cal_en=0)
Fr_rb0 = np.asarray(sdk.get_weight_int4(addr=[0, 0, 128, 128], verbose=0), dtype=float)
Fi_rb0 = np.asarray(sdk.get_weight_int4(addr=[128, 0, 128, 128], verbose=0), dtype=float)
Fr_rb = (Fr_rb0[:, 0::2] - Fr_rb0[:, 1::2]) / 15.0
Fi_rb = (Fi_rb0[:, 0::2] - Fi_rb0[:, 1::2]) / 15.0

cpu_target = Hr.astype(float) @ Fr - Hi.astype(float) @ Fi + 1j * (
             Hr.astype(float) @ Fi + Hi.astype(float) @ Fr)
cpu_readback = Hr.astype(float) @ Fr_rb - Hi.astype(float) @ Fi_rb + 1j * (
               Hr.astype(float) @ Fi_rb + Hi.astype(float) @ Fr_rb)
np.save(OUT / "H_float.npy", H)
np.save(OUT / "Hr_int8.npy", Hr); np.save(OUT / "Hi_int8.npy", Hi)
np.save(OUT / "cpu_target.npy", cpu_target); np.save(OUT / "cpu_readback_weight.npy", cpu_readback)
np.save(OUT / "Fr_readback_effective.npy", Fr_rb); np.save(OUT / "Fi_readback_effective.npy", Fi_rb)

hardware = []
for repeat in range(3):
    products = []
    for x, row0 in ((Hr, 0), (Hi, 128), (Hr, 128), (Hi, 0)):
        acc = np.zeros((64, 64), dtype=np.int64)
        for start in range(0, 128, 8):
            y = np.asarray(sdk.calculate(
                x[:, start:start + 8], addr=[row0 + start, 0, 8, 128],
                it_time=8, data_type=7, expand_mode=1, ret_mode=0), dtype=np.int64)
            acc += y[:, 0::2] - y[:, 1::2]
        products.append(acc)
    hw = products[0] - products[1] + 1j * (products[2] + products[3])
    hardware.append(hw)
    np.save(OUT / ("hardware_raw_repeat%d.npy" % (repeat + 1)), hw)
hw_mean = np.mean(hardware, axis=0)
tr, va = slice(0, 32), slice(32, 64)
results = {"weight_only_target_vs_readback_validation": complex_metrics(cpu_target[va], cpu_readback[va])}
calibration = {}
for mode, per_column in (("global", False), ("per_codeword", True)):
    er, sr, ir = fit_axis(cpu_target[tr].real, hw_mean[tr].real, hw_mean[va].real, per_column)
    ei, si, ii = fit_axis(cpu_target[tr].imag, hw_mean[tr].imag, hw_mean[va].imag, per_column)
    estimate = er + 1j * ei
    results["hardware_to_target_" + mode] = complex_metrics(cpu_target[va], estimate)
    calibration[mode] = {"real_slope": sr, "real_intercept": ir,
                         "imag_slope": si, "imag_intercept": ii}
    np.save(OUT / ("validation_estimate_%s.npy" % mode), estimate)
    rr, _, _ = fit_axis(cpu_readback[tr].real, hw_mean[tr].real, hw_mean[va].real, per_column)
    ri, _, _ = fit_axis(cpu_readback[tr].imag, hw_mean[tr].imag, hw_mean[va].imag, per_column)
    results["hardware_to_readback_" + mode] = complex_metrics(cpu_readback[va], rr + 1j * ri)
results["repeat_mean_abs_std_digital"] = float(np.mean(np.std(hardware, axis=0)))
(OUT / "calibration.json").write_text(json.dumps(calibration, indent=2))
(OUT / "report.json").write_text(json.dumps(results, indent=2))
meta["status"] = "complete"; meta["H_scale"] = Hq["scale"]
(OUT / "metadata.json").write_text(json.dumps(meta, indent=2))
print(json.dumps(results, indent=2), flush=True)
