"""Three independent HE-100 full-read trials using resident endpoint weights.

This script never programs RRAM.  It verifies all four resident weight regions,
then repeats the full 16-user x 128-codeword MVM/SLNR/Sum-rate experiment.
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
from BF_Memristor import calc_sum_rate
from adaptive_slnr_refine import complex_metrics, save_array, select
from endpoint_mvm_stage2 import endpoint_pair_mvm
from experiment_reporting import compare_final_selections, write_final_report
from He100_sdk.sdk_array_newsystem import SDKArray


DEFAULT_SOURCE = ROOT / "beamforming/full_pipeline/20260911_041250_256326_endpoint_full128"
DEFAULT_CAL = ROOT / "beamforming/region_calibration/20260911_085318_049761_matched_input_probe"
ADDR = {
    "Fr0": [0, 0, 128, 128], "Fi0": [128, 0, 128, 128],
    "Fr1": [256, 0, 128, 128], "Fi1": [384, 0, 128, 128],
}


def load_inputs(source):
    return {
        "hr": np.load(source / "03_mvm/Hr_int8.npy").astype(np.int8),
        "hi": np.load(source / "03_mvm/Hi_int8.npy").astype(np.int8),
        "cpu": np.load(source / "03_mvm/cpu_target_full128.npy"),
        "h_float": np.load(source / "03_mvm/H_float.npy"),
        "fr": np.load(source / "01_weights/Fr_ternary_full.npy"),
        "fi": np.load(source / "01_weights/Fi_ternary_full.npy"),
        "endpoints": {
            "Fr0": np.load(source / "01_weights/Fr_codes0_63_endpoint.npy"),
            "Fi0": np.load(source / "01_weights/Fi_codes0_63_endpoint.npy"),
            "Fr1": np.load(source / "01_weights/Fr_codes64_127_endpoint.npy"),
            "Fi1": np.load(source / "01_weights/Fi_codes64_127_endpoint.npy"),
        },
        "noise_int": int(json.loads(
            (source / "04_slnr/selection.json").read_text())["noise_int"]),
    }


def calibrate(raw, fit):
    return fit["slope"] * raw + fit["intercept"]


def save_pairs(folder, cpu_users, cpu_codes, rram_users, rram_codes):
    """Save both ordered selections and cross-set membership as an explicit CSV."""
    cpu_pairs = list(zip(np.asarray(cpu_users, dtype=int).tolist(),
                         np.asarray(cpu_codes, dtype=int).tolist()))
    rram_pairs = list(zip(np.asarray(rram_users, dtype=int).tolist(),
                          np.asarray(rram_codes, dtype=int).tolist()))
    cpu_set, rram_set = set(cpu_pairs), set(rram_pairs)
    with (folder / "pair_sets.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("source", "rank", "user_zero_based", "code_zero_based",
                         "same_pair_present_in_other_set"))
        for rank, pair in enumerate(cpu_pairs, 1):
            writer.writerow(("CPU_REFERENCE", rank, pair[0], pair[1], pair in rram_set))
        for rank, pair in enumerate(rram_pairs, 1):
            writer.writerow(("RRAM_SELECTION", rank, pair[0], pair[1], pair in cpu_set))


def read_region(array, x, key, args):
    return endpoint_pair_mvm(
        array, x, ADDR[key], it_time=args.it_time, seg_h=args.seg_h,
        repeats=args.read_repeats, batch_size=128, antipodal=True)


def read_full(array, data, fits, args, components_dir):
    halves = []
    for half in (0, 1):
        fr_key, fi_key = "Fr%d" % half, "Fi%d" % half
        hr_fr_raw = read_region(array, data["hr"], fr_key, args)
        hi_fi_raw = read_region(array, data["hi"], fi_key, args)
        hr_fi_raw = read_region(array, data["hr"], fi_key, args)
        hi_fr_raw = read_region(array, data["hi"], fr_key, args)
        for name, value in (
                ("hr_fr%d_raw" % half, hr_fr_raw),
                ("hi_fi%d_raw" % half, hi_fi_raw),
                ("hr_fi%d_raw" % half, hr_fi_raw),
                ("hi_fr%d_raw" % half, hi_fr_raw)):
            save_array(components_dir, name, value, True)
        real = calibrate(hr_fr_raw, fits[fr_key]) - calibrate(hi_fi_raw, fits[fi_key])
        imag = calibrate(hr_fi_raw, fits[fi_key]) + calibrate(hi_fr_raw, fits[fr_key])
        halves.append(real + 1j * imag)
    return np.concatenate(halves, axis=1)


def verify_weights(array, endpoints, folder, max_pair_error_rate, readback_count,
                   continue_on_warning=False):
    report = {}
    for key in ("Fr0", "Fi0", "Fr1", "Fi1"):
        target = np.asarray(endpoints[key], dtype=np.int8)
        target_diff = target[:, 0::2].astype(np.int16) - target[:, 1::2].astype(np.int16)
        reads, read_reports = [], []
        for index in range(1, readback_count + 1):
            actual = np.asarray(
                array.get_weight_int4(addr=ADDR[key], verbose=0), dtype=np.int8)
            reads.append(actual)
            actual_diff = (actual[:, 0::2].astype(np.int16) -
                           actual[:, 1::2].astype(np.int16))
            read_reports.append({
                "read_index": index,
                "cell_error_rate": float(np.mean(actual != target)),
                "pair_error_rate": float(np.mean(actual_diff != target_diff)),
            })
            save_array(folder, "%s_actual_read%02d" % (key, index), actual, True)
        actual = np.rint(np.median(np.stack(reads), axis=0)).astype(np.int8)
        actual_diff = actual[:, 0::2].astype(np.int16) - actual[:, 1::2].astype(np.int16)
        item = {
            "cell_error_rate": float(np.mean(actual != target)),
            "pair_error_rate": float(np.mean(actual_diff != target_diff)),
            "readback_count": readback_count,
            "individual_reads": read_reports,
        }
        report[key] = item
        save_array(folder, key + "_target", target, True)
        save_array(folder, key + "_actual_median", actual, True)
        save_array(folder, key + "_actual_difference", actual_diff, True)
    worst = max(item["pair_error_rate"] for item in report.values())
    report["worst_pair_error_rate"] = worst
    report["maximum_allowed_pair_error_rate"] = max_pair_error_rate
    report["weight_preflight_pass"] = bool(worst <= max_pair_error_rate)
    report["continued_despite_warning"] = bool(
        worst > max_pair_error_rate and continue_on_warning)
    (folder / "weight_preflight.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8")
    if worst > max_pair_error_rate and not continue_on_warning:
        raise RuntimeError(
            "resident weight preflight failed: worst pair error %.6f > %.6f" %
            (worst, max_pair_error_rate))
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-run", default=str(DEFAULT_SOURCE))
    ap.add_argument("--calibration-run", default=str(DEFAULT_CAL))
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--read-repeats", type=int, default=1)
    ap.add_argument("--seg-h", type=int, default=8)
    ap.add_argument("--it-time", type=int, default=8)
    ap.add_argument("--max-pair-error-rate", type=float, default=0.10)
    ap.add_argument("--weight-readback-count", type=int, default=3)
    ap.add_argument("--continue-on-weight-warning", action="store_true")
    ap.add_argument("--sum-rate-tolerance-pct", type=float, default=5.0)
    ap.add_argument("--execute", action="store_true")
    args = ap.parse_args()
    if min(args.trials, args.read_repeats, args.seg_h, args.it_time,
           args.weight_readback_count) < 1:
        ap.error("trial/read/timing parameters must be positive")
    source = Path(args.source_run).resolve()
    cal_run = Path(args.calibration_run).resolve()
    data = load_inputs(source)
    fits = json.loads((cal_run / "scalar_calibration.json").read_text())
    if set(fits) != set(ADDR):
        raise RuntimeError("calibration must contain Fr0, Fi0, Fr1, Fi1")
    if not args.execute:
        print("DRY_RUN_PASS trials=%d no_program=True source=%s calibration=%s" %
              (args.trials, source, cal_run))
        return

    session = (ROOT / "beamforming/results/06_repeatability" /
               (datetime.now().strftime("%Y%m%d_%H%M%S_%f") +
                "_trials%d_r%d" % (args.trials, args.read_repeats)))
    session.mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, session / "script.py")
    shutil.copy2(ROOT / "experiment_reporting.py", session / "experiment_reporting.py")
    meta = {
        "status": "started", "started_at": datetime.now().isoformat(),
        "source_run": str(source), "calibration_run": str(cal_run),
        "chip_id": 1, "trials": args.trials,
        "read_repeats_per_mvm": args.read_repeats,
        "weight_readback_count_per_trial": args.weight_readback_count,
        "continue_on_weight_warning": args.continue_on_weight_warning,
        "seg_h": args.seg_h, "it_time": args.it_time,
        "antipodal": True, "program_weights": False,
        "sum_rate_tolerance_pct": args.sum_rate_tolerance_pct,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    def write_meta():
        (session / "metadata.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8")
    write_meta()
    print("OUTPUT_DIR=" + str(session), flush=True)

    array = SDKArray(1, adc_cal_en=0)
    trial_reports = []
    p_stream_w = 10 ** ((30 - 30) / 10) / 8
    noise_w = 10 ** (((-174 + 10 * np.log10(20e6) + 9) - 30) / 10)
    cpu_power = np.rint(np.abs(data["cpu"]) ** 2).astype(np.int64)
    cpu_users, cpu_codes, cpu_score = select(cpu_power, data["noise_int"])

    for index in range(1, args.trials + 1):
        trial = session / ("trial_%02d" % index)
        for name in ("00_conditions", "01_weight_readback", "03_mvm", "04_slnr"):
            (trial / name).mkdir(parents=True, exist_ok=False)
        print("TRIAL_START %d/%d" % (index, args.trials), flush=True)
        (trial / "00_conditions" / "trial_metadata.json").write_text(
            json.dumps({
                "trial": index, "started_at": datetime.now().isoformat(),
                "chip_id": 1, "program_weights": False,
                "read_repeats_per_mvm": args.read_repeats,
                "weight_readback_count": args.weight_readback_count,
                "seg_h": args.seg_h, "it_time": args.it_time,
                "antipodal": True, "calibration": fits,
                "source_run": str(source), "calibration_run": str(cal_run),
            }, indent=2), encoding="utf-8")
        weight_report = verify_weights(
            array, data["endpoints"], trial / "01_weight_readback",
            args.max_pair_error_rate, args.weight_readback_count,
            args.continue_on_weight_warning)
        estimate = read_full(
            array, data, fits, args, trial / "03_mvm")
        power = np.rint(np.abs(estimate) ** 2).astype(np.int64)
        users, codes, score = select(power, data["noise_int"])
        save_array(trial / "03_mvm", "rram_full128", estimate, True)
        save_array(trial / "03_mvm", "cpu_target_full128", data["cpu"], True)
        save_array(trial / "04_slnr", "rram_power", power, True)
        report = compare_final_selections(
            calc_sum_rate, data["h_float"], data["fr"], data["fi"],
            cpu_users, cpu_codes, users, codes, noise_w, p_stream_w,
            args.sum_rate_tolerance_pct)
        report.update({
            "trial": index,
            "completed_at": datetime.now().isoformat(),
            "cpu_users": cpu_users.tolist(), "cpu_codes": cpu_codes.tolist(),
            "cpu_slnr_score": cpu_score,
            "rram_users": users.tolist(), "rram_codes": codes.tolist(),
            "rram_slnr_score": score,
            "mvm_metrics": complex_metrics(data["cpu"], estimate),
            "weight_preflight": weight_report,
        })
        save_pairs(trial / "04_slnr", cpu_users, cpu_codes, users, codes)
        (trial / "04_slnr" / "selection.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8")
        write_final_report(trial, report)
        trial_reports.append(report)
        (session / "trial_results.json").write_text(
            json.dumps(trial_reports, indent=2), encoding="utf-8")
        print("TRIAL_RESULT=" + json.dumps(report), flush=True)

    rates = np.asarray([r["rram_sum_rate_bps_per_hz"] for r in trial_reports])
    summary = {
        "trial_count": len(trial_reports),
        "all_trials_pass": bool(all(r["sum_rate_performance_pass"] for r in trial_reports)),
        "rram_sum_rate_mean_bps_per_hz": float(rates.mean()),
        "rram_sum_rate_std_bps_per_hz": float(rates.std()),
        "rram_sum_rate_min_bps_per_hz": float(rates.min()),
        "rram_sum_rate_max_bps_per_hz": float(rates.max()),
        "cpu_reference_sum_rate_bps_per_hz": trial_reports[0]["cpu_gold_sum_rate_bps_per_hz"],
        "pair_overlaps": [r["pair_overlap"] for r in trial_reports],
        "completed_at": datetime.now().isoformat(),
    }
    (session / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    with (session / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=summary.keys())
        writer.writeheader(); writer.writerow(summary)
    meta["status"] = "complete"
    meta["completed_at"] = summary["completed_at"]
    write_meta()
    print("FINAL_SUMMARY=" + json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
