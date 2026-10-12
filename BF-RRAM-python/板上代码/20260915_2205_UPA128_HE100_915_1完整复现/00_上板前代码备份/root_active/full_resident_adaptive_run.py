"""HE-100 full-resident 128-codeword adaptive SLNR reread experiment."""
import argparse
import hashlib
import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path("/root/He-100_Demo/Simple_MVM/boshushuxing")
sys.path[:0] = [str(ROOT), "/root/He-100_Demo"]
from BF_Memristor import calc_sum_rate
from adaptive_slnr_refine import complex_metrics, save_array, select, swap_diagnostics
from endpoint_mvm_stage2 import complex_hf_resident64
from experiment_reporting import compare_final_selections, write_final_report
from He100_sdk.sdk_array_newsystem import SDKArray

ADDR = {
    "Fr0": (0, 0, 128, 128), "Fi0": (128, 0, 128, 128),
    "Fr1": (256, 0, 128, 128), "Fi1": (384, 0, 128, 128),
}


def read_one(array, hr, hi, addr_fr, addr_fi, calibration):
    return complex_hf_resident64(
        array, hr, hi, calibration=calibration, it_time=8, seg_h=8,
        repeats=1, batch_size=128, addr_fr=addr_fr, addr_fi=addr_fi)


def read_stack(array, hr, hi, users, addr_fr, addr_fi, calibration, count, label):
    values = []
    for i in range(count):
        print("READ %s repeat %d/%d users=%s" %
              (label, i + 1, count, users.tolist()), flush=True)
        values.append(read_one(array, hr[users], hi[users], addr_fr, addr_fi, calibration))
    return np.stack(values)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--margin", type=float, default=0.25)
    ap.add_argument("--base-repeats", type=int, default=2)
    ap.add_argument("--extra-repeats", type=int, default=2)
    ap.add_argument("--prog-cycle", type=int, default=480)
    ap.add_argument("--sum-rate-tolerance-pct", type=float, default=5.0)
    ap.add_argument("--output-root", default=str(
        ROOT / "beamforming" / "results" / "04_full_resident_adaptive"))
    args = ap.parse_args()
    if min(args.base_repeats, args.extra_repeats, args.prog_cycle) < 1:
        ap.error("repeat counts and programming cycle must be positive")
    if args.sum_rate_tolerance_pct < 0:
        ap.error("--sum-rate-tolerance-pct must be non-negative")
    source = Path(args.source).resolve()
    src_meta = json.loads((source / "00_conditions" / "metadata.json").read_text())
    calibration = src_meta["calibration"]
    hr = np.load(source / "03_mvm" / "Hr_int8.npy").astype(np.int8)
    hi = np.load(source / "03_mvm" / "Hi_int8.npy").astype(np.int8)
    cpu = np.load(source / "03_mvm" / "cpu_target_full128.npy")
    h_float = np.load(source / "03_mvm" / "H_float.npy")
    fr = np.load(source / "01_weights" / "Fr_ternary_full.npy")
    fi = np.load(source / "01_weights" / "Fi_ternary_full.npy")
    endpoints = {
        "Fr0": np.load(source / "01_weights" / "Fr_codes0_63_endpoint.npy"),
        "Fi0": np.load(source / "01_weights" / "Fi_codes0_63_endpoint.npy"),
        "Fr1": np.load(source / "01_weights" / "Fr_codes64_127_endpoint.npy"),
        "Fi1": np.load(source / "01_weights" / "Fi_codes64_127_endpoint.npy"),
    }
    noise_int = int(json.loads((source / "04_slnr" / "selection.json").read_text())["noise_int"])
    if not args.execute:
        assert max(a[0] + a[2] for a in ADDR.values()) <= 576
        print("DRY_RUN_PASS layout=%s" % ADDR)
        return

    out_root = Path(args.output_root)
    out = out_root / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_margin%.3f" % args.margin)
    out.mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, out / "script.py")
    shutil.copy2(ROOT / "endpoint_mvm_stage2.py", out / "endpoint_mvm_stage2.py")
    meta = {
        "status": "started", "source": str(source), "chip_id": 1,
        "array_shape": [576, 128], "layout": {k: list(v) for k, v in ADDR.items()},
        "codes": {"Fr0/Fi0": [0, 63], "Fr1/Fi1": [64, 127]},
        "first_batch_reused_from_current_resident_state": True,
        "prog_cycle_for_second_batch": args.prog_cycle,
        "base_repeats": args.base_repeats, "extra_repeats": args.extra_repeats,
        "margin_threshold": args.margin, "seg_h": 8, "it_time": 8,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "started_at": datetime.now().isoformat(),
    }
    def write_meta():
        (out / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    write_meta()
    print("OUTPUT_DIR=" + str(out), flush=True)
    array = SDKArray(1, adc_cal_en=0)

    # Batch 0 was restored immediately before this experiment.  Capture its
    # actual state, then place batch 1 in unused rows so both batches coexist.
    actual = {}
    for key in ("Fr0", "Fi0"):
        actual[key] = np.asarray(array.get_weight_int4(addr=list(ADDR[key]), verbose=0), dtype=np.int8)
        save_array(out, key + "_actual", actual[key])
    program_seconds = {}
    for key in ("Fr1", "Fi1"):
        print("PROGRAM " + key, flush=True)
        t0 = time.time()
        array.set_weight_int4(endpoints[key], addr=list(ADDR[key]),
                              prog_cycle=args.prog_cycle, verbose=0)
        program_seconds[key] = time.time() - t0
        actual[key] = np.asarray(array.get_weight_int4(addr=list(ADDR[key]), verbose=0), dtype=np.int8)
        save_array(out, key + "_actual", actual[key])
    weight_report = {
        key: {"target_cell_error_rate": float(np.mean(actual[key] != endpoints[key]))}
        for key in ADDR
    }
    weight_report["program_seconds"] = program_seconds
    (out / "weight_report.json").write_text(json.dumps(weight_report, indent=2), encoding="utf-8")

    all_users = np.arange(hr.shape[0])
    base0 = read_stack(array, hr, hi, all_users, ADDR["Fr0"], ADDR["Fi0"],
                       calibration, args.base_repeats, "codes0_63_base")
    base1 = read_stack(array, hr, hi, all_users, ADDR["Fr1"], ADDR["Fi1"],
                       calibration, args.base_repeats, "codes64_127_base")
    save_array(out, "base_samples_codes0_63", base0)
    save_array(out, "base_samples_codes64_127", base1)
    baseline = np.concatenate((base0.mean(0), base1.mean(0)), axis=1)
    baseline_power = np.rint(np.abs(baseline) ** 2).astype(np.int64)
    diagnostic = swap_diagnostics(baseline_power, noise_int, args.margin)
    target = np.asarray(diagnostic["target_users"], dtype=int)
    print("ADAPTIVE_TARGET=" + json.dumps(diagnostic), flush=True)

    extra0 = read_stack(array, hr, hi, target, ADDR["Fr0"], ADDR["Fi0"],
                        calibration, args.extra_repeats, "codes0_63_extra")
    extra1 = read_stack(array, hr, hi, target, ADDR["Fr1"], ADDR["Fi1"],
                        calibration, args.extra_repeats, "codes64_127_extra")
    save_array(out, "extra_samples_codes0_63", extra0)
    save_array(out, "extra_samples_codes64_127", extra1)
    refined = baseline.copy()
    refined[target, :64] = np.concatenate((base0[:, target], extra0), axis=0).mean(0)
    refined[target, 64:] = np.concatenate((base1[:, target], extra1), axis=0).mean(0)
    refined_power = np.rint(np.abs(refined) ** 2).astype(np.int64)
    refined_diagnostic = swap_diagnostics(refined_power, noise_int, args.margin)
    save_array(out, "baseline_full128", baseline, True)
    save_array(out, "baseline_power", baseline_power, True)
    save_array(out, "refined_full128", refined, True)
    save_array(out, "refined_power", refined_power, True)

    cpu_power = np.rint(np.abs(cpu) ** 2).astype(np.int64)
    cpu_users, cpu_codes, cpu_score = select(cpu_power, noise_int)
    base_users, base_codes, base_score = select(baseline_power, noise_int)
    ref_users, ref_codes, ref_score = select(refined_power, noise_int)
    p_stream_w = 10 ** ((30 - 30) / 10) / 8
    noise_w = 10 ** (((-174 + 10 * np.log10(20e6) + 9) - 30) / 10)
    cpu_pairs = set(zip(cpu_users.tolist(), cpu_codes.tolist()))
    result = {
        "baseline": {"users": base_users.tolist(), "codes": base_codes.tolist(),
                     "score": base_score, "metrics": complex_metrics(cpu, baseline),
                     "exact_cpu_pair_overlap": len(cpu_pairs & set(zip(base_users.tolist(), base_codes.tolist())))},
        "refined": {"users": ref_users.tolist(), "codes": ref_codes.tolist(),
                    "score": ref_score, "metrics": complex_metrics(cpu, refined),
                    "exact_cpu_pair_overlap": len(cpu_pairs & set(zip(ref_users.tolist(), ref_codes.tolist())))},
        "cpu": {"users": cpu_users.tolist(), "codes": cpu_codes.tolist(), "score": cpu_score},
        "target_users": target.tolist(),
        "rows_reread": int(len(target)), "rows_total": int(len(all_users)),
        "baseline_nearest_gap": diagnostic["nearest_trials"][0]["gap"],
        "refined_nearest_gap": refined_diagnostic["nearest_trials"][0]["gap"],
    }
    result["final_comparison"] = compare_final_selections(
        calc_sum_rate, h_float, fr, fi,
        cpu_users, cpu_codes, ref_users, ref_codes,
        noise_w, p_stream_w, args.sum_rate_tolerance_pct)
    result["cpu"]["sum_rate_bps_per_hz"] = result["final_comparison"][
        "cpu_gold_sum_rate_bps_per_hz"]
    result["refined"]["sum_rate_bps_per_hz"] = result["final_comparison"][
        "rram_sum_rate_bps_per_hz"]
    (out / "baseline_diagnostic.json").write_text(json.dumps(diagnostic, indent=2), encoding="utf-8")
    (out / "refined_diagnostic.json").write_text(json.dumps(refined_diagnostic, indent=2), encoding="utf-8")
    (out / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    write_final_report(out, result["final_comparison"])
    meta["status"] = "complete"
    meta["target_users"] = target.tolist()
    meta["completed_at"] = datetime.now().isoformat()
    meta["final_resident_codewords"] = [0, 127]
    write_meta()
    print("FINAL_RESULT=" + json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
