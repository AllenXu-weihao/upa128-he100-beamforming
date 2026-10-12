"""Independent-input calibration for four resident HE-100 endpoint regions."""
import json
import sys
from datetime import datetime
from pathlib import Path
import numpy as np

ROOT = Path("/root/He-100_Demo/Simple_MVM/boshushuxing")
sys.path[:0] = [str(ROOT), "/root/He-100_Demo"]
from BF_Memristor import quantize_complex, umi_sc_channel
from adaptive_slnr_refine import complex_metrics, save_array, select
from endpoint_mvm_stage2 import endpoint_pair_mvm
from He100_sdk.sdk_array_newsystem import SDKArray

ADDR = {"Fr0": [0, 0, 128, 128], "Fi0": [128, 0, 128, 128],
        "Fr1": [256, 0, 128, 128], "Fi1": [384, 0, 128, 128]}


def effective(readback):
    return (readback[:, 0::2].astype(float) - readback[:, 1::2].astype(float)) / 15.0


def raw_mvm(array, x, addr, repeats=2):
    return endpoint_pair_mvm(array, x, addr, it_time=8, seg_h=8,
                             repeats=repeats, batch_size=128, antipodal=True)


def fit_scalar(raw, expected):
    x, y = raw.ravel(), expected.ravel()
    a, b = np.polyfit(x, y, 1)
    return {"slope": float(a), "intercept": float(b)}


def fit_columns(raw, expected):
    xm, ym = raw.mean(0), expected.mean(0)
    dx = raw - xm
    den = np.sum(dx * dx, axis=0)
    slope = np.sum(dx * (expected - ym), axis=0) / np.maximum(den, 1e-12)
    intercept = ym - slope * xm
    return slope, intercept


def apply_scalar(raw, fit):
    return fit["slope"] * raw + fit["intercept"]


src = ROOT / "beamforming/full_pipeline/20260911_041250_256326_endpoint_full128"
resident = sorted((ROOT / "beamforming/full_resident_adaptive").iterdir())[-1]
out = ROOT / "beamforming/region_calibration" / (
    datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_matched_input_probe")
out.mkdir(parents=True)
hr = np.load(src / "03_mvm/Hr_int8.npy").astype(np.int8)
hi = np.load(src / "03_mvm/Hi_int8.npy").astype(np.int8)
cpu_target = np.load(src / "03_mvm/cpu_target_full128.npy")
cpu_actual = np.load(resident / "cpu_actual_readback_weight_full128.npy")
noise = int(json.loads((src / "04_slnr/selection.json").read_text())["noise_int"])

actual = {key: np.load(resident / (key + "_actual.npy")) for key in ADDR}
qeff = {key: effective(value) for key, value in actual.items()}

# Build independent probe vectors with the same int8 amplitude distribution as
# the validation channel. Circular shifts and sign flips preserve row energy
# while changing the antenna-to-weight pairing and hence the expected outputs.
rng = np.random.default_rng(20260914)
pool = np.concatenate((hr, hi), axis=0)
xcal = np.empty((128, 128), dtype=np.int8)
for row in range(len(xcal)):
    source = pool[int(rng.integers(0, len(pool)))]
    shift = int(rng.integers(1, source.size))
    sign = -1 if int(rng.integers(0, 2)) else 1
    xcal[row] = sign * np.roll(source, shift)
save_array(out, "calibration_inputs_int8", xcal, True)

array = SDKArray(1, adc_cal_en=0)
fits_scalar, fits_column = {}, {}
for key in ("Fr0", "Fi0", "Fr1", "Fi1"):
    print("CALIBRATE " + key, flush=True)
    raw = raw_mvm(array, xcal, ADDR[key], repeats=2)
    expected = xcal.astype(float) @ qeff[key]
    save_array(out, key + "_cal_raw", raw)
    save_array(out, key + "_cal_expected", expected)
    fits_scalar[key] = fit_scalar(raw, expected)
    slope, intercept = fit_columns(raw, expected)
    fits_column[key] = {"slope": slope.tolist(), "intercept": intercept.tolist()}

(out / "scalar_calibration.json").write_text(json.dumps(fits_scalar, indent=2), encoding="utf-8")
(out / "column_calibration.json").write_text(json.dumps(fits_column, indent=2), encoding="utf-8")

def read_validation_half(index):
    suffix = str(index)
    raw = {
        "hr_fr": raw_mvm(array, hr, ADDR["Fr" + suffix], repeats=2),
        "hi_fr": raw_mvm(array, hi, ADDR["Fr" + suffix], repeats=2),
        "hr_fi": raw_mvm(array, hr, ADDR["Fi" + suffix], repeats=2),
        "hi_fi": raw_mvm(array, hi, ADDR["Fi" + suffix], repeats=2),
    }
    for name, value in raw.items():
        save_array(out, "half%d_%s_raw" % (index, name), value)
    fr_key, fi_key = "Fr" + suffix, "Fi" + suffix
    fs, is_ = fits_scalar[fr_key], fits_scalar[fi_key]
    scalar = (apply_scalar(raw["hr_fr"], fs) - apply_scalar(raw["hi_fi"], is_) +
              1j * (apply_scalar(raw["hr_fi"], is_) + apply_scalar(raw["hi_fr"], fs)))
    fa, fb = (np.asarray(fits_column[fr_key][x]) for x in ("slope", "intercept"))
    ia, ib = (np.asarray(fits_column[fi_key][x]) for x in ("slope", "intercept"))
    column = (fa * raw["hr_fr"] + fb - (ia * raw["hi_fi"] + ib) +
              1j * ((ia * raw["hr_fi"] + ib) + (fa * raw["hi_fr"] + fb)))
    return scalar, column

scalar_halves, column_halves = [], []
for half in (0, 1):
    print("VALIDATE half%d" % half, flush=True)
    scalar, column = read_validation_half(half)
    scalar_halves.append(scalar)
    column_halves.append(column)
scalar_full = np.concatenate(scalar_halves, axis=1)
column_full = np.concatenate(column_halves, axis=1)
save_array(out, "region_scalar_full128", scalar_full, True)
save_array(out, "region_column_full128", column_full, True)

cpu_power = np.rint(np.abs(cpu_target) ** 2).astype(np.int64)
cu, cc, cs = select(cpu_power, noise)
cpu_pairs = set(zip(cu.tolist(), cc.tolist()))
result = {"cpu": {"users": cu.tolist(), "codes": cc.tolist(), "score": cs}}
for name, value in (("region_scalar", scalar_full), ("region_per_column", column_full)):
    power = np.rint(np.abs(value) ** 2).astype(np.int64)
    users, codes, score = select(power, noise)
    result[name] = {
        "vs_actual_weight": complex_metrics(cpu_actual, value),
        "vs_target_weight": complex_metrics(cpu_target, value),
        "users": users.tolist(), "codes": codes.tolist(), "score": score,
        "exact_cpu_pair_overlap": len(cpu_pairs & set(zip(users.tolist(), codes.tolist()))),
    }
(out / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
(out / "metadata.json").write_text(json.dumps({
    "status": "complete", "chip_id": 1,
    "training": "128 circular-shift/sign-flip probes matched to Hr/Hi int8 amplitude distribution, seed 20260914",
    "validation": "original beamforming H seed 1", "read_repeats": 2,
    "seg_h": 8, "it_time": 8, "resident_source": str(resident),
    "completed_at": datetime.now().isoformat(), "final_resident_codewords": [0, 127]}, indent=2), encoding="utf-8")
print("OUTPUT_DIR=" + str(out), flush=True)
print("FINAL_RESULT=" + json.dumps(result), flush=True)
