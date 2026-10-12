"""HE-100 stage-2 precoding experiment for the fixed trial-2 selection.

The original full codebook remains resident in rows 0..511.  This script uses
only rows 512..543 for four 8x128 endpoint-pair tiles that implement W.T for
the selected eight streams.  It programs, verifies, calibrates, sends exact
orthogonal complex pilots, estimates the effective beamformer, and evaluates
Sum-rate under one common total-power constraint.
"""
import argparse
import csv
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np


ROOT = Path("/root/He-100_Demo/Simple_MVM/boshushuxing")
sys.path[:0] = [str(ROOT), "/root/He-100_Demo"]
from endpoint_mvm_stage2 import endpoint_pair_mvm
from He100_sdk.sdk_array_newsystem import SDKArray


SOURCE = ROOT / "beamforming/full_pipeline/20260911_041250_256326_endpoint_full128"
TRIAL2 = (ROOT / "beamforming/results/06_repeatability"
          / "20260914_171959_479275_trials3_r1/trial_02")
RESULT_ROOT = ROOT / "beamforming/results/07_rram_precoding"

ADDR = {
    "Wr0": [512, 0, 8, 128],
    "Wi0": [520, 0, 8, 128],
    "Wr1": [528, 0, 8, 128],
    "Wi1": [536, 0, 8, 128],
}

AUDIT_VERSION = "endpoint_differential_mvm_v1_20260915"
DECODE_UNCERTAIN = 99


def save_array(folder, name, value, csv_output=True):
    folder.mkdir(parents=True, exist_ok=True)
    value = np.asarray(value)
    np.save(folder / (name + ".npy"), value)
    if not csv_output:
        return
    if np.iscomplexobj(value):
        np.savetxt(folder / (name + "_real.csv"), value.real,
                   delimiter=",", fmt="%.12g")
        np.savetxt(folder / (name + "_imag.csv"), value.imag,
                   delimiter=",", fmt="%.12g")
    else:
        fmt = "%d" if np.issubdtype(value.dtype, np.integer) else "%.12g"
        np.savetxt(folder / (name + ".csv"), value, delimiter=",", fmt=fmt)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False),
                    encoding="utf-8")


def hadamard(order):
    matrix = np.ones((1, 1), dtype=np.int8)
    while matrix.shape[0] < order:
        matrix = np.block([[matrix, matrix], [matrix, -matrix]])
    if matrix.shape != (order, order):
        raise ValueError("order must be a power of two")
    return matrix


def endpoint_encode(q):
    q = np.asarray(q, dtype=np.int8)
    if not np.all(np.isin(q, (-1, 0, 1))):
        raise ValueError("endpoint source must be ternary")
    out = np.full((q.shape[0], q.shape[1] * 2), -8, dtype=np.int8)
    out[:, 0::2][q > 0] = 7
    out[:, 1::2][q < 0] = 7
    return out


def normalized_columns(w):
    denom = np.maximum(np.linalg.norm(w, axis=0, keepdims=True),
                       np.finfo(float).eps)
    return w / denom


def normalized_total_power(w, streams=8):
    denom = max(float(np.linalg.norm(w, "fro")), np.finfo(float).eps)
    return w * (np.sqrt(float(streams)) / denom)


def rate_details(h_selected, w, noise_w, p_stream_w):
    gain = np.asarray(h_selected) @ np.asarray(w)
    power = np.abs(gain) ** 2
    signal = np.diag(power)
    interference = power.sum(axis=1) - signal
    sinr = p_stream_w * signal / (p_stream_w * interference + noise_w)
    rate = np.log2(1.0 + sinr)
    return {
        "sum_rate_bps_per_hz": float(rate.sum()),
        "effective_channel": gain,
        "power": power,
        "signal": signal,
        "interference": interference,
        "sinr": sinr,
        "stream_rate": rate,
        "beamformer_frobenius_power": float(np.linalg.norm(w, "fro") ** 2),
    }


def complex_metrics(reference, estimate):
    reference = np.asarray(reference)
    estimate = np.asarray(estimate)
    denom = max(float(np.mean(np.abs(reference) ** 2)), 1e-15)
    ref0 = reference.ravel() - reference.mean()
    est0 = estimate.ravel() - estimate.mean()
    return {
        "complex_nrmse": float(np.sqrt(
            np.mean(np.abs(estimate - reference) ** 2) / denom)),
        "complex_correlation": float(abs(np.vdot(ref0, est0)) /
            max(float(np.linalg.norm(ref0) * np.linalg.norm(est0)), 1e-15)),
        "max_absolute_error": float(np.max(np.abs(estimate - reference))),
    }


def save_rate(folder, label, details, users, codes):
    save_array(folder, label + "_effective_channel",
               details["effective_channel"], True)
    save_array(folder, label + "_power", details["power"], True)
    rows = []
    for index in range(len(users)):
        rows.append({
            "stream": index + 1,
            "user_zero_based": int(users[index]),
            "code_zero_based": int(codes[index]),
            "signal_power": float(details["signal"][index]),
            "interference_power": float(details["interference"][index]),
            "sinr": float(details["sinr"][index]),
            "rate_bps_per_hz": float(details["stream_rate"][index]),
        })
    with (folder / (label + "_per_stream.csv")).open(
            "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    summary = {
        "sum_rate_bps_per_hz": details["sum_rate_bps_per_hz"],
        "beamformer_frobenius_power": details["beamformer_frobenius_power"],
        "per_stream": rows,
    }
    write_json(folder / (label + ".json"), summary)
    return summary


def decode_endpoint_difference(difference, positive_threshold=10,
                               zero_threshold=5):
    """Decode endpoint differences using strict three-level guard bands."""
    if positive_threshold <= zero_threshold:
        raise ValueError("positive_threshold must exceed zero_threshold")
    difference = np.asarray(difference, dtype=np.int16)
    decoded = np.full(difference.shape, DECODE_UNCERTAIN, dtype=np.int8)
    decoded[difference > positive_threshold] = 1
    decoded[difference < -positive_threshold] = -1
    decoded[np.abs(difference) < zero_threshold] = 0
    return decoded


def weight_audit(actual, target, positive_threshold=10, zero_threshold=5,
                 grade_a_tolerance=1, grade_b_tolerance=2):
    """Audit logical class and continuous endpoint-difference accuracy."""
    actual = np.asarray(actual, dtype=np.int16)
    target = np.asarray(target, dtype=np.int16)
    if actual.shape != target.shape or actual.ndim != 2 or actual.shape[1] % 2:
        raise ValueError("actual/target must be equal-shape 2-D endpoint matrices")
    actual_diff = actual[:, 0::2] - actual[:, 1::2]
    target_diff = target[:, 0::2] - target[:, 1::2]
    if np.any(target_diff % 15 != 0):
        raise ValueError("target endpoint differences must be -15/0/+15")
    target_q = (target_diff // 15).astype(np.int8)
    if not np.all(np.isin(target_q, (-1, 0, 1))):
        raise ValueError("target endpoint source must be ternary")
    decoded = decode_endpoint_difference(
        actual_diff, positive_threshold, zero_threshold)
    uncertain = decoded == DECODE_UNCERTAIN
    logical_correct = decoded == target_q
    clear_wrong = ~(uncertain | logical_correct)
    continuous = actual_diff.astype(np.float64) / 15.0
    continuous_error = continuous - target_q.astype(np.float64)
    denom = max(float(np.mean(target_q.astype(np.float64) ** 2)), 1e-15)
    class_metrics = {}
    for value, name in ((1, "pos"), (0, "zero"), (-1, "neg")):
        mask = target_q == value
        count = int(np.sum(mask))
        class_metrics[name] = {
            "target_count": count,
            "logical_correct_rate": (
                None if count == 0 else float(np.mean(logical_correct[mask]))
            ),
            "uncertain_rate": (
                None if count == 0 else float(np.mean(uncertain[mask]))
            ),
            "clear_wrong_rate": (
                None if count == 0 else float(np.mean(clear_wrong[mask]))
            ),
        }
    metrics = {
        "audit_version": AUDIT_VERSION,
        "decode_rule": {
            "positive": "d > +%d" % positive_threshold,
            "zero": "abs(d) < %d" % zero_threshold,
            "negative": "d < -%d" % positive_threshold,
            "boundaries": "equal-to-threshold values are uncertain",
        },
        "logical_correct_rate": float(np.mean(logical_correct)),
        "uncertain_rate": float(np.mean(uncertain)),
        "clear_wrong_rate": float(np.mean(clear_wrong)),
        "logical_fail_rate": float(np.mean(~logical_correct)),
        "continuous_weight_mae": float(np.mean(np.abs(continuous_error))),
        "continuous_weight_nrmse": float(np.sqrt(
            np.mean(continuous_error ** 2) / denom)),
        "grade_a_tolerance_codes": int(grade_a_tolerance),
        "grade_a_rate": float(np.mean(
            np.abs(actual_diff - target_diff) <= grade_a_tolerance)),
        "grade_b_tolerance_codes": int(grade_b_tolerance),
        "grade_b_rate": float(np.mean(
            np.abs(actual_diff - target_diff) <= grade_b_tolerance)),
        "exact_cell_error_rate": float(np.mean(actual != target)),
        "exact_pair_error_rate": float(np.mean(actual_diff != target_diff)),
        "classes": class_metrics,
    }
    return metrics, actual_diff, target_q, decoded, continuous


def weight_audit_pass(metrics, args):
    return bool(
        metrics["logical_fail_rate"] <= args.max_logical_fail_rate
        and metrics["clear_wrong_rate"] <= args.max_clear_wrong_rate
        and metrics["continuous_weight_nrmse"] <= args.max_weight_nrmse
        and metrics["grade_b_rate"] >= args.min_grade_b_rate
    )


def program_and_verify(array, key, target, addr, out_dir, args):
    key_dir = out_dir / key
    key_dir.mkdir(parents=True, exist_ok=True)
    before = np.asarray(array.get_weight_int4(addr=addr, verbose=0), dtype=np.int8)
    save_array(key_dir, "before_program", before, True)
    save_array(key_dir, "target", target, True)
    attempts = []
    final_actual = None
    for attempt in range(1, args.max_program_attempts + 1):
        attempt_dir = key_dir / ("attempt_%02d" % attempt)
        attempt_dir.mkdir(parents=True, exist_ok=True)
        mapping = array.set_weight_int4(
            target, addr=addr, prog_cycle=args.prog_cycle,
            verbose=0, return_log=1)
        reads = []
        for read_index in range(1, args.weight_readbacks + 1):
            actual = np.asarray(
                array.get_weight_int4(addr=addr, verbose=0), dtype=np.int8)
            reads.append(actual)
            save_array(attempt_dir, "read_%02d" % read_index, actual, True)
        final_actual = np.rint(np.median(np.stack(reads), axis=0)).astype(np.int8)
        audit, diff, target_q, decoded, continuous = weight_audit(
            final_actual, target,
            positive_threshold=args.positive_threshold,
            zero_threshold=args.zero_threshold,
            grade_a_tolerance=args.grade_a_tolerance,
            grade_b_tolerance=args.grade_b_tolerance)
        attempt_pass = weight_audit_pass(audit, args)
        save_array(attempt_dir, "median", final_actual, True)
        save_array(attempt_dir, "median_pair_difference", diff, True)
        save_array(attempt_dir, "target_ternary", target_q, True)
        save_array(attempt_dir, "decoded_ternary_99_uncertain", decoded, True)
        save_array(attempt_dir, "continuous_weight", continuous, True)
        item = {
            "attempt": attempt,
            # He100 SDK's set_weight_int4 wrapper prints the mapping result but
            # does not return the value (it returns None on this installation).
            # Programming/readback verification below is the authoritative
            # success criterion, so keep the SDK field nullable.
            "mapping_success_pct_reported_by_sdk": (
                None if mapping is None else float(mapping)
            ),
            "audit": audit,
            "pass": attempt_pass,
        }
        attempts.append(item)
        write_json(attempt_dir / "metrics.json", item)
        print(("PROGRAM_VERIFY key=%s attempt=%d logical_fail=%.6f "
               "clear_wrong=%.6f weight_nrmse=%.6f grade_b=%.6f "
               "exact_pair_error=%.6f pass=%s") %
              (key, attempt, audit["logical_fail_rate"],
               audit["clear_wrong_rate"], audit["continuous_weight_nrmse"],
               audit["grade_b_rate"], audit["exact_pair_error_rate"],
               attempt_pass), flush=True)
        if attempt_pass:
            break
    final_audit, final_diff, target_q, decoded, continuous = weight_audit(
        final_actual, target,
        positive_threshold=args.positive_threshold,
        zero_threshold=args.zero_threshold,
        grade_a_tolerance=args.grade_a_tolerance,
        grade_b_tolerance=args.grade_b_tolerance)
    final_pass = weight_audit_pass(final_audit, args)
    save_array(key_dir, "final_actual", final_actual, True)
    save_array(key_dir, "final_pair_difference", final_diff, True)
    save_array(key_dir, "final_target_ternary", target_q, True)
    save_array(key_dir, "final_decoded_ternary_99_uncertain", decoded, True)
    save_array(key_dir, "final_continuous_weight", continuous, True)
    result = {
        "key": key,
        "addr": list(addr),
        "attempts": attempts,
        "final_audit": final_audit,
        "acceptance": {
            "max_logical_fail_rate": args.max_logical_fail_rate,
            "max_clear_wrong_rate": args.max_clear_wrong_rate,
            "max_weight_nrmse": args.max_weight_nrmse,
            "min_grade_b_rate": args.min_grade_b_rate,
        },
        "pass": final_pass,
    }
    write_json(key_dir / "final_result.json", result)
    return result


def read_tile(array, x, key, args):
    return endpoint_pair_mvm(
        array, np.asarray(x, dtype=np.int8), ADDR[key],
        it_time=args.it_time, seg_h=8, repeats=args.read_repeats,
        batch_size=128, antipodal=True)


def fit_columns(raw, ideal):
    raw = np.asarray(raw, dtype=float)
    ideal = np.asarray(ideal, dtype=float)
    slopes = np.zeros(raw.shape[1], dtype=float)
    intercepts = np.zeros(raw.shape[1], dtype=float)
    for col in range(raw.shape[1]):
        design = np.column_stack((raw[:, col], np.ones(raw.shape[0])))
        coef = np.linalg.lstsq(design, ideal[:, col], rcond=None)[0]
        slopes[col], intercepts[col] = coef
    return slopes, intercepts


def apply_fit(raw, fit):
    return np.asarray(raw, dtype=float) * fit["slope"][None, :] + \
        fit["intercept"][None, :]


def calibrate_tiles(array, q_tiles, out_dir, args):
    rng = np.random.default_rng(args.seed)
    amplitudes = np.asarray([8, 16, 24, 32, 48], dtype=np.int8)
    n_train, n_valid = 160, 80
    train_amp = rng.choice(amplitudes, size=(n_train, 1))
    valid_amp = rng.choice(amplitudes, size=(n_valid, 1))
    train_sign = rng.choice(np.asarray([-1, 0, 1], dtype=np.int8),
                            size=(n_train, 8), p=[0.4, 0.2, 0.4])
    valid_sign = rng.choice(np.asarray([-1, 0, 1], dtype=np.int8),
                            size=(n_valid, 8), p=[0.4, 0.2, 0.4])
    train_x = (train_sign * train_amp).astype(np.int8)
    valid_x = (valid_sign * valid_amp).astype(np.int8)
    save_array(out_dir, "train_input", train_x, True)
    save_array(out_dir, "validation_input", valid_x, True)
    fits, reports = {}, {}
    for key in ("Wr0", "Wi0", "Wr1", "Wi1"):
        ideal_train = train_x.astype(np.int64) @ q_tiles[key].astype(np.int64)
        ideal_valid = valid_x.astype(np.int64) @ q_tiles[key].astype(np.int64)
        raw_train = read_tile(array, train_x, key, args)
        raw_valid = read_tile(array, valid_x, key, args)
        slope, intercept = fit_columns(raw_train, ideal_train)
        fit = {"slope": slope, "intercept": intercept}
        estimate_valid = apply_fit(raw_valid, fit)
        metrics = complex_metrics(ideal_valid.astype(float), estimate_valid)
        metrics.update({
            "slope_min": float(slope.min()),
            "slope_max": float(slope.max()),
            "slope_median": float(np.median(slope)),
            "intercept_min": float(intercept.min()),
            "intercept_max": float(intercept.max()),
            "validation_samples": n_valid,
        })
        fits[key] = fit
        reports[key] = metrics
        save_array(out_dir, key + "_train_ideal", ideal_train, True)
        save_array(out_dir, key + "_train_raw", raw_train, True)
        save_array(out_dir, key + "_validation_ideal", ideal_valid, True)
        save_array(out_dir, key + "_validation_raw", raw_valid, True)
        save_array(out_dir, key + "_validation_estimate", estimate_valid, True)
        save_array(out_dir, key + "_slope", slope, True)
        save_array(out_dir, key + "_intercept", intercept, True)
        print("CALIBRATION key=%s valid_nrmse=%.6f" %
              (key, metrics["complex_nrmse"]), flush=True)
    write_json(out_dir / "calibration_report.json", reports)
    return fits, reports


def rram_complex_precoding(array, pilot, amplitudes, fits, out_dir, args):
    scaled = amplitudes[:, None] * pilot
    sr = np.rint(scaled.real).astype(np.int8)
    si = np.rint(scaled.imag).astype(np.int8)
    save_array(out_dir, "pilot_base", pilot, True)
    save_array(out_dir, "input_real_int8", sr, True)
    save_array(out_dir, "input_imag_int8", si, True)
    halves = []
    raw_ranges = {}
    for half in (0, 1):
        wr_key, wi_key = "Wr%d" % half, "Wi%d" % half
        raw_wr_sr = read_tile(array, sr.T, wr_key, args)
        raw_wi_si = read_tile(array, si.T, wi_key, args)
        raw_wi_sr = read_tile(array, sr.T, wi_key, args)
        raw_wr_si = read_tile(array, si.T, wr_key, args)
        for name, value in (
                ("wr_sr_%d" % half, raw_wr_sr),
                ("wi_si_%d" % half, raw_wi_si),
                ("wi_sr_%d" % half, raw_wi_sr),
                ("wr_si_%d" % half, raw_wr_si)):
            save_array(out_dir, name + "_raw", value, True)
            raw_ranges[name] = {
                "min": float(np.min(value)), "max": float(np.max(value)),
                "max_abs": float(np.max(np.abs(value))),
            }
        real = apply_fit(raw_wr_sr, fits[wr_key]) - apply_fit(raw_wi_si, fits[wi_key])
        imag = apply_fit(raw_wi_sr, fits[wi_key]) + apply_fit(raw_wr_si, fits[wr_key])
        halves.append(real + 1j * imag)
    xhat_t = np.concatenate(halves, axis=1)
    xhat = xhat_t.T
    save_array(out_dir, "rram_tx", xhat, True)
    write_json(out_dir / "raw_ranges.json", raw_ranges)
    return xhat, scaled


def estimate_beamformer(xhat, base_pilot):
    gram = base_pilot @ base_pilot.conj().T
    return xhat @ base_pilot.conj().T @ np.linalg.inv(gram)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--run-label", default="20260915_1")
    parser.add_argument("--chip-id", type=int, default=1)
    parser.add_argument("--prog-cycle", type=int, default=480)
    parser.add_argument("--max-program-attempts", type=int, default=3)
    parser.add_argument("--weight-readbacks", type=int, default=3)
    parser.add_argument("--positive-threshold", type=int, default=10)
    parser.add_argument("--zero-threshold", type=int, default=5)
    parser.add_argument("--grade-a-tolerance", type=int, default=1)
    parser.add_argument("--grade-b-tolerance", type=int, default=2)
    parser.add_argument("--max-logical-fail-rate", type=float, default=0.01)
    parser.add_argument("--max-clear-wrong-rate", type=float, default=0.001)
    parser.add_argument("--max-weight-nrmse", type=float, default=0.03)
    parser.add_argument("--min-grade-b-rate", type=float, default=0.99)
    parser.add_argument("--it-time", type=int, default=8)
    parser.add_argument("--read-repeats", type=int, default=2)
    parser.add_argument("--pilot-block-repeats", type=int, default=8)
    parser.add_argument("--trials-per-amplitude", type=int, default=3)
    parser.add_argument("--amplitudes", default="8,16,24,32,48")
    parser.add_argument("--seed", type=int, default=20260914)
    args = parser.parse_args()
    if not args.run_label or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
                                 for ch in args.run_label):
        parser.error("run-label must contain only letters, digits, '_' or '-'")
    if args.positive_threshold <= args.zero_threshold:
        parser.error("positive-threshold must exceed zero-threshold")
    if args.grade_b_tolerance < args.grade_a_tolerance:
        parser.error("grade-b-tolerance must be >= grade-a-tolerance")
    amplitude_list = [int(value) for value in args.amplitudes.split(",")]
    if min(amplitude_list) < 1 or max(amplitude_list) > 63:
        parser.error("amplitudes must stay in 1..63 for conservative int8 use")

    selection = json.loads(
        (TRIAL2 / "05_final_results/final_comparison.json").read_text(
            encoding="utf-8"))
    users = np.asarray(selection["rram_users"], dtype=int)
    codes = np.asarray(selection["rram_codes"], dtype=int)
    cpu_users = np.asarray(selection["cpu_users"], dtype=int)
    cpu_codes = np.asarray(selection["cpu_codes"], dtype=int)
    fr = np.load(SOURCE / "01_weights/Fr_ternary_full.npy").astype(np.int8)
    fi = np.load(SOURCE / "01_weights/Fi_ternary_full.npy").astype(np.int8)
    h_float = np.load(SOURCE / "03_mvm/H_float.npy")
    w_raw = fr[:, codes].astype(float) + 1j * fi[:, codes].astype(float)
    w_cpu_raw = (fr[:, cpu_codes].astype(float) +
                 1j * fi[:, cpu_codes].astype(float))
    norms = np.linalg.norm(w_raw, axis=0)
    q_tiles = {
        "Wr0": fr[:64, codes].T,
        "Wi0": fi[:64, codes].T,
        "Wr1": fr[64:, codes].T,
        "Wi1": fi[64:, codes].T,
    }
    endpoint_tiles = {key: endpoint_encode(value)
                      for key, value in q_tiles.items()}
    noise_w = 10 ** (((-174 + 10 * np.log10(20e6) + 9) - 30) / 10)
    p_stream_w = 1.0 / 8.0
    cpu_rate = rate_details(
        h_float[cpu_users], normalized_columns(w_cpu_raw), noise_w, p_stream_w)
    selected_ideal_rate = rate_details(
        h_float[users], normalized_columns(w_raw), noise_w, p_stream_w)

    print("DRY_LAYOUT=%s" % json.dumps(ADDR), flush=True)
    print("FIXED_USERS=%s" % users.tolist(), flush=True)
    print("FIXED_CODES=%s" % codes.tolist(), flush=True)
    print("CPU_REFERENCE_RATE=%.12f" % cpu_rate["sum_rate_bps_per_hz"], flush=True)
    print("SELECTED_IDEAL_RATE=%.12f" %
          selected_ideal_rate["sum_rate_bps_per_hz"], flush=True)
    if not args.execute:
        print("DRY_RUN_PASS add --execute for hardware programming", flush=True)
        return

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    out = RESULT_ROOT / (
        stamp + "_" + args.run_label + "_trial02_fixed_rram_precoding")
    dirs = {name: out / name for name in (
        "00_conditions", "01_target", "02_program_readback",
        "03_calibration", "04_pilots", "05_effective_beamformer", "06_rate")}
    for folder in dirs.values():
        folder.mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, out / "script.py")
    metadata = {
        "status": "started",
        "started_at": datetime.now().isoformat(),
        "run_label": args.run_label,
        "weight_audit_version": AUDIT_VERSION,
        "chip_id": args.chip_id,
        "source": str(SOURCE),
        "selection_source": str(TRIAL2),
        "users_zero_based": users.tolist(),
        "codes_zero_based": codes.tolist(),
        "cpu_users_zero_based": cpu_users.tolist(),
        "cpu_codes_zero_based": cpu_codes.tolist(),
        "addresses": ADDR,
        "original_full_codebook_rows_preserved": [0, 511],
        "new_precoder_rows": [512, 543],
        "parameters": vars(args),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    write_json(dirs["00_conditions"] / "metadata.json", metadata)
    save_array(dirs["01_target"], "W_raw_selected", w_raw, True)
    save_array(dirs["01_target"], "W_ideal_column_normalized",
               normalized_columns(w_raw), True)
    save_array(dirs["01_target"], "selected_code_norms", norms, True)
    for key in q_tiles:
        save_array(dirs["01_target"], key + "_ternary", q_tiles[key], True)
        save_array(dirs["01_target"], key + "_endpoint", endpoint_tiles[key], True)
    write_json(dirs["00_conditions"] / "fixed_selection.json", {
        "users_zero_based": users.tolist(), "codes_zero_based": codes.tolist(),
        "cpu_users_zero_based": cpu_users.tolist(),
        "cpu_codes_zero_based": cpu_codes.tolist(),
    })

    array = SDKArray(args.chip_id, adc_cal_en=0)
    program_report = {}
    for key in ("Wr0", "Wi0", "Wr1", "Wi1"):
        program_report[key] = program_and_verify(
            array, key, endpoint_tiles[key], ADDR[key],
            dirs["02_program_readback"], args)
    worst_logical_fail = max(
        item["final_audit"]["logical_fail_rate"]
        for item in program_report.values())
    worst_clear_wrong = max(
        item["final_audit"]["clear_wrong_rate"]
        for item in program_report.values())
    worst_weight_nrmse = max(
        item["final_audit"]["continuous_weight_nrmse"]
        for item in program_report.values())
    worst_exact_pair_error = max(
        item["final_audit"]["exact_pair_error_rate"]
        for item in program_report.values())
    minimum_grade_b = min(
        item["final_audit"]["grade_b_rate"]
        for item in program_report.values())
    weight_program_pass = all(
        item["pass"] for item in program_report.values())
    write_json(dirs["02_program_readback"] / "program_summary.json", {
        "audit_version": AUDIT_VERSION,
        "tiles": program_report,
        "worst_logical_fail_rate": worst_logical_fail,
        "worst_clear_wrong_rate": worst_clear_wrong,
        "worst_continuous_weight_nrmse": worst_weight_nrmse,
        "minimum_grade_b_rate": minimum_grade_b,
        "worst_exact_pair_error_rate_diagnostic": worst_exact_pair_error,
        "pass": weight_program_pass,
    })
    if not weight_program_pass:
        metadata["status"] = "aborted_weight_error"
        metadata["weight_program_summary"] = {
            "worst_logical_fail_rate": worst_logical_fail,
            "worst_clear_wrong_rate": worst_clear_wrong,
            "worst_continuous_weight_nrmse": worst_weight_nrmse,
            "minimum_grade_b_rate": minimum_grade_b,
            "worst_exact_pair_error_rate_diagnostic": worst_exact_pair_error,
        }
        metadata["completed_at"] = datetime.now().isoformat()
        write_json(dirs["00_conditions"] / "metadata.json", metadata)
        raise RuntimeError("precoder weight audit failed MVM-grade thresholds")

    # Readback-derived CPU proxy isolates the programmed-weight contribution.
    # It is not a conductance measurement; the subsequent F*s experiment remains
    # the authoritative end-to-end analog result.
    writeback_tiles = {
        key: np.load(dirs["02_program_readback"] / key /
                     "final_continuous_weight.npy")
        for key in ("Wr0", "Wi0", "Wr1", "Wi1")
    }
    w_writeback_raw = (
        np.concatenate((writeback_tiles["Wr0"].T,
                        writeback_tiles["Wr1"].T), axis=0)
        + 1j * np.concatenate((writeback_tiles["Wi0"].T,
                               writeback_tiles["Wi1"].T), axis=0)
    )
    w_write_target_power = normalized_total_power(w_raw, 8)
    w_writeback_power = normalized_total_power(w_writeback_raw, 8)
    writeback_metrics = complex_metrics(
        w_write_target_power, w_writeback_power)
    write_target_rate = rate_details(
        h_float[users], w_write_target_power, noise_w, p_stream_w)
    writeback_rate = rate_details(
        h_float[users], w_writeback_power, noise_w, p_stream_w)
    save_array(dirs["02_program_readback"],
               "W_write_target_total_power_normalized",
               w_write_target_power, True)
    save_array(dirs["02_program_readback"],
               "W_writeback_proxy_raw", w_writeback_raw, True)
    save_array(dirs["02_program_readback"],
               "W_writeback_proxy_total_power_normalized",
               w_writeback_power, True)
    write_json(dirs["02_program_readback"] /
               "writeback_proxy_metrics.json", {
                   "scope": "CPU proxy from get_weight_int4 endpoint differences",
                   "caveat": "not a direct conductance or analog MVM measurement",
                   "matrix_metrics": writeback_metrics,
                   "target_total_power_sum_rate_bps_per_hz":
                       write_target_rate["sum_rate_bps_per_hz"],
                   "writeback_proxy_sum_rate_bps_per_hz":
                       writeback_rate["sum_rate_bps_per_hz"],
                   "loss_bps_per_hz": (
                       writeback_rate["sum_rate_bps_per_hz"]
                       - write_target_rate["sum_rate_bps_per_hz"]),
               })
    save_rate(dirs["06_rate"],
              "B1_rram_selection_write_target_total_power",
              write_target_rate, users, codes)
    save_rate(dirs["06_rate"],
              "B2_rram_selection_weight_readback_proxy",
              writeback_rate, users, codes)

    fits, calibration_report = calibrate_tiles(
        array, q_tiles, dirs["03_calibration"], args)
    base_h = hadamard(8).astype(float)
    base_block = (1.0 + 1.0j) * base_h
    pilot = np.tile(base_block, args.pilot_block_repeats)
    all_trials = []
    for nominal_amp in amplitude_list:
        stream_amplitudes = np.maximum(
            1, np.rint(nominal_amp * norms.min() / norms)).astype(np.int8)
        target_amp = w_raw * stream_amplitudes[None, :]
        target_power_normalized = normalized_total_power(target_amp, 8)
        matched_rate = rate_details(
            h_float[users], target_power_normalized, noise_w, p_stream_w)
        amp_trials = []
        for trial_index in range(1, args.trials_per_amplitude + 1):
            pilot_dir = (dirs["04_pilots"] / ("amp_%02d" % nominal_amp)
                         / ("trial_%02d" % trial_index))
            pilot_dir.mkdir(parents=True, exist_ok=True)
            xhat, scaled_pilot = rram_complex_precoding(
                array, pilot, stream_amplitudes, fits, pilot_dir, args)
            weff = estimate_beamformer(xhat, pilot)
            weff_power_normalized = normalized_total_power(weff, 8)
            metrics = complex_metrics(target_amp, weff)
            metrics_power = complex_metrics(
                target_power_normalized, weff_power_normalized)
            measured_rate = rate_details(
                h_float[users], weff_power_normalized, noise_w, p_stream_w)
            effective_dir = (dirs["05_effective_beamformer"] /
                             ("amp_%02d_trial_%02d" %
                              (nominal_amp, trial_index)))
            rate_dir = (dirs["06_rate"] /
                        ("amp_%02d_trial_%02d" %
                         (nominal_amp, trial_index)))
            effective_dir.mkdir(parents=True, exist_ok=True)
            rate_dir.mkdir(parents=True, exist_ok=True)
            save_array(effective_dir, "W_target_with_input_gain", target_amp, True)
            save_array(effective_dir, "W_effective_rram", weff, True)
            save_array(effective_dir, "W_target_total_power_normalized",
                       target_power_normalized, True)
            save_array(effective_dir, "W_effective_total_power_normalized",
                       weff_power_normalized, True)
            save_array(effective_dir, "target_gram",
                       target_power_normalized.conj().T @ target_power_normalized,
                       True)
            save_array(effective_dir, "rram_gram",
                       weff_power_normalized.conj().T @ weff_power_normalized,
                       True)
            write_json(effective_dir / "metrics.json", {
                "before_total_power_normalization": metrics,
                "after_total_power_normalization": metrics_power,
                "stream_input_amplitudes": stream_amplitudes.tolist(),
            })
            measured_summary = save_rate(
                rate_dir, "rram_measured_precoder", measured_rate, users, codes)
            trial_result = {
                "nominal_amplitude": nominal_amp,
                "trial": trial_index,
                "stream_input_amplitudes": stream_amplitudes.tolist(),
                "matched_quantized_input_sum_rate_bps_per_hz":
                    matched_rate["sum_rate_bps_per_hz"],
                "rram_measured_sum_rate_bps_per_hz":
                    measured_rate["sum_rate_bps_per_hz"],
                "beamformer_nrmse_before_power_normalization":
                    metrics["complex_nrmse"],
                "beamformer_nrmse_after_power_normalization":
                    metrics_power["complex_nrmse"],
                "beamformer_correlation_after_power_normalization":
                    metrics_power["complex_correlation"],
                "rram_total_beamformer_power":
                    measured_summary["beamformer_frobenius_power"],
            }
            write_json(rate_dir / "trial_result.json", trial_result)
            amp_trials.append(trial_result)
            all_trials.append(trial_result)
            print("PRECODING_RESULT amp=%d trial=%d rate=%.12f nrmse=%.6f" %
                  (nominal_amp, trial_index,
                   measured_rate["sum_rate_bps_per_hz"],
                   metrics_power["complex_nrmse"]), flush=True)
        save_rate(dirs["06_rate"], "amp_%02d_matched_cpu" % nominal_amp,
                  matched_rate, users, codes)

    amplitude_summary = []
    for nominal_amp in amplitude_list:
        rows = [item for item in all_trials
                if item["nominal_amplitude"] == nominal_amp]
        rates = np.asarray([item["rram_measured_sum_rate_bps_per_hz"]
                            for item in rows], dtype=float)
        nrmse = np.asarray([
            item["beamformer_nrmse_after_power_normalization"]
            for item in rows], dtype=float)
        amplitude_summary.append({
            "nominal_amplitude": nominal_amp,
            "stream_input_amplitudes": rows[0]["stream_input_amplitudes"],
            "matched_quantized_input_sum_rate_bps_per_hz":
                rows[0]["matched_quantized_input_sum_rate_bps_per_hz"],
            "rram_rate_mean_bps_per_hz": float(rates.mean()),
            "rram_rate_std_bps_per_hz": float(rates.std()),
            "rram_rate_median_bps_per_hz": float(np.median(rates)),
            "rram_rate_min_bps_per_hz": float(rates.min()),
            "rram_rate_max_bps_per_hz": float(rates.max()),
            "beamformer_nrmse_mean": float(nrmse.mean()),
            "beamformer_nrmse_std": float(nrmse.std()),
        })
    recommended = min(amplitude_summary,
                      key=lambda item: item["beamformer_nrmse_mean"])
    final_summary = {
        "status": "complete",
        "completed_at": datetime.now().isoformat(),
        "run_label": args.run_label,
        "fixed_users_zero_based": users.tolist(),
        "fixed_codes_zero_based": codes.tolist(),
        "comparison": {
            "A_cpu_selection_cpu_ideal_precoder_bps_per_hz":
                cpu_rate["sum_rate_bps_per_hz"],
            "B_rram_selection_cpu_ideal_precoder_bps_per_hz":
                selected_ideal_rate["sum_rate_bps_per_hz"],
            "B1_rram_selection_write_target_total_power_bps_per_hz":
                write_target_rate["sum_rate_bps_per_hz"],
            "B2_rram_selection_weight_readback_proxy_bps_per_hz":
                writeback_rate["sum_rate_bps_per_hz"],
            "B2_weight_readback_proxy_matrix_metrics": writeback_metrics,
            "C_rram_selection_rram_precoder_recommended_amplitude":
                recommended,
        },
        "amplitudes": amplitude_summary,
        "weight_program": {
            "audit_version": AUDIT_VERSION,
            "worst_logical_fail_rate": worst_logical_fail,
            "worst_clear_wrong_rate": worst_clear_wrong,
            "worst_continuous_weight_nrmse": worst_weight_nrmse,
            "minimum_grade_b_rate": minimum_grade_b,
            "worst_exact_pair_error_rate_diagnostic":
                worst_exact_pair_error,
            "tiles": program_report,
        },
        "calibration": calibration_report,
        "selection_to_ideal_gain_bps_per_hz":
            selected_ideal_rate["sum_rate_bps_per_hz"] -
            cpu_rate["sum_rate_bps_per_hz"],
        "recommended_rram_precoder_loss_vs_selected_ideal_bps_per_hz":
            recommended["rram_rate_mean_bps_per_hz"] -
            selected_ideal_rate["sum_rate_bps_per_hz"],
        "weight_readback_proxy_loss_vs_write_target_bps_per_hz":
            writeback_rate["sum_rate_bps_per_hz"] -
            write_target_rate["sum_rate_bps_per_hz"],
    }
    save_rate(dirs["06_rate"], "A_cpu_selection_cpu_ideal",
              cpu_rate, cpu_users, cpu_codes)
    save_rate(dirs["06_rate"], "B_rram_selection_cpu_ideal",
              selected_ideal_rate, users, codes)
    write_json(out / "summary.json", final_summary)
    with (out / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        fields = list(amplitude_summary[0].keys())
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(amplitude_summary)
    lines = [
        "# HE-100 固定实验2配对的实际RRAM预编码实验",
        "",
        "- CPU选择 + CPU理想预编码：`%.10f bit/s/Hz`" %
        cpu_rate["sum_rate_bps_per_hz"],
        "- RRAM选择 + CPU理想预编码：`%.10f bit/s/Hz`" %
        selected_ideal_rate["sum_rate_bps_per_hz"],
        "- 同配对写入目标（统一总功率）：`%.10f bit/s/Hz`" %
        write_target_rate["sum_rate_bps_per_hz"],
        "- 写后读回权重CPU代理速率：`%.10f bit/s/Hz`" %
        writeback_rate["sum_rate_bps_per_hz"],
        "- 推荐幅度（按最低波束矩阵NRMSE选择）：`%d`" %
        recommended["nominal_amplitude"],
        "- RRAM选择 + 实际RRAM预编码平均速率：`%.10f bit/s/Hz`" %
        recommended["rram_rate_mean_bps_per_hz"],
        "- 实际RRAM预编码速率标准差：`%.10f bit/s/Hz`" %
        recommended["rram_rate_std_bps_per_hz"],
        "- 推荐幅度的平均波束矩阵NRMSE：`%.8f`" %
        recommended["beamformer_nrmse_mean"],
        "- 写入后最差逻辑失败率：`%.4f%%`" %
        (100.0 * worst_logical_fail),
        "- 写入后最差连续权重NRMSE：`%.4f%%`" %
        (100.0 * worst_weight_nrmse),
        "- 四区最低B级权重比例：`%.4f%%`" %
        (100.0 * minimum_grade_b),
        "- 旧精确差值错误率（仅诊断）：`%.4f%%`" %
        (100.0 * worst_exact_pair_error),
        "",
        "推荐幅度依据是最低平均波束矩阵NRMSE，不使用最高Sum-rate挑选，避免结果筛选偏差。",
    ]
    (out / "README_实验总结.md").write_text("\n".join(lines) + "\n",
                                                encoding="utf-8")
    metadata["status"] = "complete"
    metadata["completed_at"] = datetime.now().isoformat()
    metadata["result_summary"] = str(out / "summary.json")
    write_json(dirs["00_conditions"] / "metadata.json", metadata)
    print("FINAL_SUMMARY=" + json.dumps(final_summary), flush=True)
    print("RESULT_DIR=%s" % out, flush=True)


if __name__ == "__main__":
    main()
