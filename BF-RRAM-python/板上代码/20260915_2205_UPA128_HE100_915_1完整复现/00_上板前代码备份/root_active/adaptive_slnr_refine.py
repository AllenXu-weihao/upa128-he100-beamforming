"""Adaptive HE-100 reread for SLNR decisions near a swap boundary.

This script refines a completed two-batch endpoint experiment.  It assumes
that codewords 64..127 from the source run are still resident when it starts.
Only user rows participating in the selected solution or a near-best swap are
reread.  Batch 64..127 is reread first; batch 0..63 is then restored and read.
"""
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
from BF_Memristor import assign_codes, calc_sum_rate, slnr_swap_select
from endpoint_mvm_stage2 import complex_hf_resident64
from He100_sdk.sdk_array_newsystem import SDKArray


def save_array(folder, name, value, csv=False):
    np.save(folder / (name + ".npy"), value)
    if csv:
        matrix = np.column_stack((value.real, value.imag)) if np.iscomplexobj(value) else value
        np.savetxt(folder / (name + ".csv"), matrix, delimiter=",", fmt="%.10g")


def complex_metrics(reference, estimate):
    denom = max(float(np.mean(np.abs(reference) ** 2)), 1e-12)
    ref0 = reference.ravel() - reference.mean()
    est0 = estimate.ravel() - estimate.mean()
    p0, p1 = np.abs(reference) ** 2, np.abs(estimate) ** 2
    return {
        "complex_nrmse": float(np.sqrt(np.mean(np.abs(estimate - reference) ** 2) / denom)),
        "complex_correlation": float(abs(np.vdot(ref0, est0)) /
                                     max(np.linalg.norm(ref0) * np.linalg.norm(est0), 1e-12)),
        "power_correlation": float(np.corrcoef(p0.ravel(), p1.ravel())[0, 1]),
        "top1_code_agreement": float(np.mean(np.argmax(p0, axis=1) == np.argmax(p1, axis=1))),
    }


def select(power, noise_int, max_pass=8):
    """Run swap passes to a practical fixed point (the kernel exits early)."""
    users, codes, score = slnr_swap_select(power, 8, 0.8, noise_int, max_pass, 16)
    return users, codes, float(score)


def swap_diagnostics(power, noise_int, margin_threshold):
    users, codes, score = select(power, noise_int)
    trials = []
    for pos in range(len(users)):
        for candidate in range(power.shape[0]):
            if candidate in users:
                continue
            trial_users = users.copy()
            trial_users[pos] = candidate
            trial_codes, trial_score = assign_codes(
                power, trial_users, 0.8, noise_int, 16)
            trials.append({
                "gap": float(score - trial_score),
                "replace_position": int(pos),
                "removed_user": int(users[pos]),
                "candidate_user": int(candidate),
                "trial_score": float(trial_score),
                "trial_users": trial_users.tolist(),
                "trial_codes": trial_codes.tolist(),
            })
    trials.sort(key=lambda x: x["gap"])
    near = [x for x in trials if x["gap"] <= margin_threshold]
    target_users = set(map(int, users))
    for trial in near:
        target_users.update(map(int, trial["trial_users"]))
    return {
        "selected_users": users.tolist(), "selected_codes": codes.tolist(),
        "score": score, "margin_threshold": margin_threshold,
        "nearest_trials": trials[:16], "near_boundary_trials": near,
        "target_users": sorted(target_users),
    }


def read_samples(array, hr, hi, users, calibration, count, label):
    samples = []
    for index in range(count):
        print("REREAD %s repeat %d/%d users=%s" %
              (label, index + 1, count, users.tolist()), flush=True)
        samples.append(complex_hf_resident64(
            array, hr[users], hi[users], calibration=calibration,
            it_time=8, seg_h=8, repeats=1, batch_size=128))
    return np.stack(samples, axis=0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--margin", type=float, default=0.25,
                        help="SLNR score gap in bit/s/Hz that triggers reread")
    parser.add_argument("--extra-repeats", type=int, default=2)
    parser.add_argument("--first-batch-repeats", type=int, default=4)
    parser.add_argument("--prog-cycle", type=int, default=480)
    args = parser.parse_args()
    if min(args.extra_repeats, args.first_batch_repeats, args.prog_cycle) < 1:
        parser.error("repeat counts and programming cycle must be positive")

    source = Path(args.source).resolve()
    source_meta = json.loads((source / "00_conditions" / "metadata.json").read_text())
    if source_meta.get("status") != "complete":
        raise RuntimeError("source experiment is not complete")
    baseline = np.load(source / "03_mvm" / "rram_full128.npy")
    cpu = np.load(source / "03_mvm" / "cpu_target_full128.npy")
    hr = np.load(source / "03_mvm" / "Hr_int8.npy").astype(np.int8)
    hi = np.load(source / "03_mvm" / "Hi_int8.npy").astype(np.int8)
    noise_int = int(json.loads((source / "04_slnr" / "selection.json").read_text())["noise_int"])
    calibration = source_meta["calibration"]
    baseline_power = np.rint(np.abs(baseline) ** 2).astype(np.int64)
    diagnostic = swap_diagnostics(baseline_power, noise_int, args.margin)
    target = np.asarray(diagnostic["target_users"], dtype=int)
    print("BASE_DIAGNOSTIC=" + json.dumps(diagnostic), flush=True)
    if not args.execute:
        print("DRY_RUN target_users=%s; add --execute" % target.tolist())
        return

    out = source / "05_adaptive_slnr" / (
        datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_margin%.3f" % args.margin)
    out.mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, out / "script.py")
    metadata = {
        "status": "started", "source": str(source), "chip_id": 1,
        "source_final_resident_codewords": source_meta.get("final_resident_codewords"),
        "margin_threshold": args.margin, "target_users": target.tolist(),
        "baseline_effective_repeats": 2, "extra_second_batch_repeats": args.extra_repeats,
        "fresh_first_batch_repeats": args.first_batch_repeats,
        "prog_cycle": args.prog_cycle, "seg_h": 8, "it_time": 8,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "started_at": datetime.now().isoformat(),
    }
    def write_meta():
        (out / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    write_meta()
    (out / "baseline_diagnostic.json").write_text(json.dumps(diagnostic, indent=2), encoding="utf-8")
    save_array(out, "baseline_full128", baseline)
    print("OUTPUT_DIR=" + str(out), flush=True)

    array = SDKArray(1, adc_cal_en=0)
    # The completed source run leaves codewords 64..127 resident.
    current_fr = np.asarray(array.get_weight_int4(addr=[0, 0, 128, 128], verbose=0), dtype=np.int8)
    current_fi = np.asarray(array.get_weight_int4(addr=[128, 0, 128, 128], verbose=0), dtype=np.int8)
    target_fr_1 = np.load(source / "01_weights" / "Fr_codes64_127_endpoint.npy")
    target_fi_1 = np.load(source / "01_weights" / "Fi_codes64_127_endpoint.npy")
    resident_check = {
        "Fr_target_cell_error_rate": float(np.mean(current_fr != target_fr_1)),
        "Fi_target_cell_error_rate": float(np.mean(current_fi != target_fi_1)),
    }
    (out / "resident_check.json").write_text(json.dumps(resident_check, indent=2), encoding="utf-8")

    second_extra = read_samples(array, hr, hi, target, calibration,
                                args.extra_repeats, "codes64_127")
    save_array(out, "codes64_127_extra_samples", second_extra)
    # Baseline is already a mean of two physical repetitions.
    refined_second = (
        2.0 * baseline[target, 64:128] + second_extra.sum(axis=0)
    ) / (2 + args.extra_repeats)

    # Restore first batch because it was overwritten by the second batch.
    target_fr_0 = np.load(source / "01_weights" / "Fr_codes0_63_endpoint.npy")
    target_fi_0 = np.load(source / "01_weights" / "Fi_codes0_63_endpoint.npy")
    print("RESTORE_START codes0_63 Fr", flush=True)
    t0 = time.time()
    array.set_weight_int4(target_fr_0, addr=[0, 0, 128, 128],
                          prog_cycle=args.prog_cycle, verbose=0)
    fr_seconds = time.time() - t0
    print("RESTORE_START codes0_63 Fi", flush=True)
    t0 = time.time()
    array.set_weight_int4(target_fi_0, addr=[128, 0, 128, 128],
                          prog_cycle=args.prog_cycle, verbose=0)
    fi_seconds = time.time() - t0
    restored_fr = np.asarray(array.get_weight_int4(addr=[0, 0, 128, 128], verbose=0), dtype=np.int8)
    restored_fi = np.asarray(array.get_weight_int4(addr=[128, 0, 128, 128], verbose=0), dtype=np.int8)
    save_array(out, "codes0_63_Fr_restored", restored_fr)
    save_array(out, "codes0_63_Fi_restored", restored_fi)
    first_samples = read_samples(array, hr, hi, target, calibration,
                                 args.first_batch_repeats, "codes0_63")
    save_array(out, "codes0_63_fresh_samples", first_samples)
    refined_first = first_samples.mean(axis=0)

    refined = baseline.copy()
    refined[target, 0:64] = refined_first
    refined[target, 64:128] = refined_second
    save_array(out, "refined_full128", refined, True)
    power = np.rint(np.abs(refined) ** 2).astype(np.int64)
    save_array(out, "refined_power", power, True)
    refined_diagnostic = swap_diagnostics(power, noise_int, args.margin)
    save_array(out, "target_users_repeat_std_codes0_63", first_samples.std(axis=0))
    save_array(out, "target_users_repeat_std_codes64_127", second_extra.std(axis=0))

    users, codes, score = select(power, noise_int)
    fr = np.load(source / "01_weights" / "Fr_ternary_full.npy")
    fi = np.load(source / "01_weights" / "Fi_ternary_full.npy")
    h_float = np.load(source / "03_mvm" / "H_float.npy")
    raw_w = fr[:, codes] + 1j * fi[:, codes]
    w = raw_w / np.maximum(np.linalg.norm(raw_w, axis=0, keepdims=True), np.finfo(float).eps)
    bw, nf_db, ptx_dbm = 20e6, 9, 30
    p_stream_w = 10 ** ((ptx_dbm - 30) / 10) / 8
    noise_w = 10 ** (((-174 + 10 * np.log10(bw) + nf_db) - 30) / 10)
    result = {
        "baseline": {
            "users": diagnostic["selected_users"], "codes": diagnostic["selected_codes"],
            "score": diagnostic["score"], "metrics": complex_metrics(cpu, baseline),
        },
        "refined": {
            "users": users.tolist(), "codes": codes.tolist(), "score": score,
            "sum_rate_bps_per_hz": calc_sum_rate(h_float[users], w, noise_w, p_stream_w),
            "metrics": complex_metrics(cpu, refined),
        },
        "same_selection": bool(users.tolist() == diagnostic["selected_users"] and
                               codes.tolist() == diagnostic["selected_codes"]),
        "target_users": target.tolist(),
        "baseline_nearest_gap": diagnostic["nearest_trials"][0]["gap"],
        "refined_nearest_gap": refined_diagnostic["nearest_trials"][0]["gap"],
        "restored_first_batch": {
            "Fr_program_seconds": fr_seconds, "Fi_program_seconds": fi_seconds,
            "Fr_target_cell_error_rate": float(np.mean(restored_fr != target_fr_0)),
            "Fi_target_cell_error_rate": float(np.mean(restored_fi != target_fi_0)),
        },
    }
    (out / "refined_diagnostic.json").write_text(json.dumps(refined_diagnostic, indent=2), encoding="utf-8")
    (out / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    metadata["status"] = "complete"
    metadata["completed_at"] = datetime.now().isoformat()
    metadata["final_resident_codewords"] = [0, 63]
    write_meta()
    print("FINAL_RESULT=" + json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
