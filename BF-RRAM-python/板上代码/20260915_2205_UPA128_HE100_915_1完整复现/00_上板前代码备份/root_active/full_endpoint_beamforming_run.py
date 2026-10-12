"""Full 128-codeword HE-100 beamforming run with endpoint-pair weights."""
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
from BF_Memristor import (calc_sum_rate, quantize_complex, slnr_swap_select,
                          umi_sc_channel)
from endpoint_mvm_stage2 import complex_hf_resident64
from experiment_reporting import compare_final_selections, write_final_report
from He100_sdk.sdk_array_newsystem import SDKArray

BASE = ROOT / "beamforming"


def endpoint_encode(q):
    q = np.asarray(q, dtype=np.int8)
    if not np.isin(q, (-1, 0, 1)).all():
        raise ValueError("endpoint encoding requires ternary weights")
    target = np.full((q.shape[0], q.shape[1] * 2), -8, dtype=np.int8)
    target[:, 0::2] = np.where(q == 1, 7, -8)
    target[:, 1::2] = np.where(q == -1, 7, -8)
    if not np.array_equal(target[:, 0::2].astype(np.int16) -
                          target[:, 1::2].astype(np.int16), q.astype(np.int16) * 15):
        raise RuntimeError("endpoint mapping self-check failed")
    return target


def complex_metrics(reference, estimate):
    denom = max(float(np.mean(np.abs(reference) ** 2)), 1e-12)
    nrmse = float(np.sqrt(np.mean(np.abs(estimate - reference) ** 2) / denom))
    ref0 = reference.ravel() - reference.mean()
    est0 = estimate.ravel() - estimate.mean()
    correlation = float(abs(np.vdot(ref0, est0)) /
                        max(np.linalg.norm(ref0) * np.linalg.norm(est0), 1e-12))
    p0, p1 = np.abs(reference) ** 2, np.abs(estimate) ** 2
    return {
        "complex_nrmse": nrmse,
        "complex_correlation": correlation,
        "power_correlation": float(np.corrcoef(p0.ravel(), p1.ravel())[0, 1]),
        "top1_code_agreement": float(np.mean(np.argmax(p0, axis=1) == np.argmax(p1, axis=1))),
    }


def save_array(folder, name, value, csv=False):
    np.save(folder / (name + ".npy"), value)
    if csv:
        matrix = np.column_stack((value.real, value.imag)) if np.iscomplexobj(value) else value
        np.savetxt(folder / (name + ".csv"), matrix, delimiter=",", fmt="%.10g")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true", help="program RRAM and run full experiment")
    parser.add_argument("--prog-cycle", type=int, default=480)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--output-root", default=str(BASE / "results" / "03_full_pipeline"))
    parser.add_argument("--sum-rate-tolerance-pct", type=float, default=5.0)
    args = parser.parse_args()
    if args.prog_cycle < 1:
        parser.error("--prog-cycle must be positive")
    if args.sum_rate_tolerance_pct < 0:
        parser.error("--sum-rate-tolerance-pct must be non-negative")

    nt = nc = 128
    users_total, users_selected = 16, 8
    alpha, swap_pass, nb_h, nb_w, nb_slnr = 0.8, 1, 8, 2, 16
    calibration = {
        "real": {"slope": 0.5393787456467364, "intercept": -0.039648930684160845},
        "imag": {"slope": 0.5293486089574702, "intercept": -0.4539364479550233},
    }
    fc, bw, nf_db, ptx_dbm = 3.5e9, 20e6, 9, 30
    cfg = dict(h_bs=10, h_ut=1.5, d_min=10, d_max=250,
               sector_deg=120, l_min=1, l_max=8)
    rng = np.random.default_rng(args.seed)
    H, channel = umi_sc_channel(users_total, nt, fc, cfg, rng)
    Hq = quantize_complex(H, nb_h)
    Hr, Hi, Sh = Hq["real"].astype(np.int8), Hq["imag"].astype(np.int8), Hq["scale"]
    directions = -1 + 2 * np.arange(nc) / nc
    F = np.exp(-1j * np.pi * np.arange(nt)[:, None] * directions) / np.sqrt(nt)
    Fq = quantize_complex(F, nb_w)
    Fr, Fi, Scb = Fq["real"].astype(np.int8), Fq["imag"].astype(np.int8), Fq["scale"]
    if not args.execute:
        for half in range(2):
            endpoint_encode(Fr[:, half * 64:(half + 1) * 64])
            endpoint_encode(Fi[:, half * 64:(half + 1) * 64])
        print("DRY_RUN_PASS full 128-codeword mapping; add --execute")
        return

    out = Path(args.output_root) / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") +
                                   "_endpoint_full128")
    out.mkdir(parents=True, exist_ok=False)
    for name in ("00_conditions", "01_weights", "02_readback", "03_mvm", "04_slnr"):
        (out / name).mkdir()
    shutil.copy2(__file__, out / "00_conditions" / "script.py")
    shutil.copy2(ROOT / "endpoint_mvm_stage2.py", out / "00_conditions" / "endpoint_mvm_stage2.py")
    meta = {
        "status": "started", "chip_id": 1, "Nt": nt, "Nc": nc,
        "B": users_total, "K": users_selected, "seed": args.seed,
        "nb_h": nb_h, "nb_w": nb_w, "nb_slnr": nb_slnr,
        "prog_cycle": args.prog_cycle, "seg_h": 8, "it_time": 8,
        "antipodal": True, "read_repeats": 2,
        "calibration": calibration, "board_started_at": datetime.now().isoformat(),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "layout": "two sequential 64-codeword batches reuse chip1 rows0:256 cols0:128",
    }
    def write_meta():
        (out / "00_conditions" / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    write_meta()
    print("OUTPUT_DIR=" + str(out), flush=True)
    save_array(out / "03_mvm", "H_float", H)
    save_array(out / "03_mvm", "Hr_int8", Hr, True)
    save_array(out / "03_mvm", "Hi_int8", Hi, True)
    save_array(out / "01_weights", "Fr_ternary_full", Fr, True)
    save_array(out / "01_weights", "Fi_ternary_full", Fi, True)

    array = SDKArray(1, adc_cal_en=0)
    hw_halves, cpu_halves, rb_halves, half_reports = [], [], [], []
    for half in range(2):
        first, stop = half * 64, (half + 1) * 64
        tag = "codes%d_%d" % (first, stop - 1)
        fr = Fr[:, first:stop]
        fi = Fi[:, first:stop]
        fr_endpoint, fi_endpoint = endpoint_encode(fr), endpoint_encode(fi)
        save_array(out / "01_weights", "Fr_" + tag + "_endpoint", fr_endpoint, True)
        save_array(out / "01_weights", "Fi_" + tag + "_endpoint", fi_endpoint, True)
        before_fr = np.asarray(array.get_weight_int4(addr=[0, 0, 128, 128], verbose=0), dtype=np.int8)
        before_fi = np.asarray(array.get_weight_int4(addr=[128, 0, 128, 128], verbose=0), dtype=np.int8)
        save_array(out / "02_readback", "Fr_" + tag + "_before", before_fr)
        save_array(out / "02_readback", "Fi_" + tag + "_before", before_fi)
        print("PROGRAM_START " + tag + " Fr", flush=True)
        t0 = time.time()
        array.set_weight_int4(fr_endpoint, addr=[0, 0, 128, 128],
                              prog_cycle=args.prog_cycle, verbose=0)
        fr_seconds = time.time() - t0
        print("PROGRAM_START " + tag + " Fi", flush=True)
        t0 = time.time()
        array.set_weight_int4(fi_endpoint, addr=[128, 0, 128, 128],
                              prog_cycle=args.prog_cycle, verbose=0)
        fi_seconds = time.time() - t0
        read_fr = np.asarray(array.get_weight_int4(addr=[0, 0, 128, 128], verbose=0), dtype=np.int8)
        read_fi = np.asarray(array.get_weight_int4(addr=[128, 0, 128, 128], verbose=0), dtype=np.int8)
        save_array(out / "02_readback", "Fr_" + tag + "_actual", read_fr, True)
        save_array(out / "02_readback", "Fi_" + tag + "_actual", read_fi, True)
        fr_eff = (read_fr[:, 0::2].astype(float) - read_fr[:, 1::2]) / 15.0
        fi_eff = (read_fi[:, 0::2].astype(float) - read_fi[:, 1::2]) / 15.0
        cpu = Hr.astype(float) @ fr - Hi.astype(float) @ fi + 1j * (
              Hr.astype(float) @ fi + Hi.astype(float) @ fr)
        rb_cpu = Hr.astype(float) @ fr_eff - Hi.astype(float) @ fi_eff + 1j * (
                 Hr.astype(float) @ fi_eff + Hi.astype(float) @ fr_eff)
        print("MVM_START " + tag, flush=True)
        hw = complex_hf_resident64(array, Hr, Hi, calibration=calibration,
                                   it_time=8, seg_h=8, repeats=2, batch_size=128)
        save_array(out / "03_mvm", "cpu_target_" + tag, cpu)
        save_array(out / "03_mvm", "cpu_readback_" + tag, rb_cpu)
        save_array(out / "03_mvm", "rram_" + tag, hw)
        report = {
            "batch": tag, "Fr_program_seconds": fr_seconds, "Fi_program_seconds": fi_seconds,
            "Fr_cell_error_rate": float(np.mean(read_fr != fr_endpoint)),
            "Fi_cell_error_rate": float(np.mean(read_fi != fi_endpoint)),
            "Fr_pair_error_rate": float(np.mean((read_fr[:, 0::2] - read_fr[:, 1::2]) != fr * 15)),
            "Fi_pair_error_rate": float(np.mean((read_fi[:, 0::2] - read_fi[:, 1::2]) != fi * 15)),
            "weight_only": complex_metrics(cpu, rb_cpu),
            "rram_vs_cpu": complex_metrics(cpu, hw),
        }
        half_reports.append(report)
        (out / "03_mvm" / "half_reports.json").write_text(json.dumps(half_reports, indent=2), encoding="utf-8")
        print(json.dumps(report), flush=True)
        hw_halves.append(hw); cpu_halves.append(cpu); rb_halves.append(rb_cpu)

    hw_full = np.concatenate(hw_halves, axis=1)
    cpu_full = np.concatenate(cpu_halves, axis=1)
    rb_full = np.concatenate(rb_halves, axis=1)
    save_array(out / "03_mvm", "rram_full128", hw_full, True)
    save_array(out / "03_mvm", "cpu_target_full128", cpu_full, True)
    save_array(out / "03_mvm", "cpu_readback_full128", rb_full, True)
    power_hw = np.rint(np.abs(hw_full) ** 2).astype(np.int64)
    power_cpu = np.rint(np.abs(cpu_full) ** 2).astype(np.int64)
    save_array(out / "04_slnr", "power_rram", power_hw, True)
    save_array(out / "04_slnr", "power_cpu", power_cpu, True)
    p_stream_w = 10 ** ((ptx_dbm - 30) / 10) / users_selected
    noise_w = 10 ** (((-174 + 10 * np.log10(bw) + nf_db) - 30) / 10)
    scale2 = (Sh * Scb) ** 2
    noise_int = max(1, int(np.rint(noise_w / max(p_stream_w * scale2, np.finfo(float).eps))))
    selected = {}
    for name, power in (("rram", power_hw), ("cpu", power_cpu)):
        selected_users, selected_codes, score = slnr_swap_select(
            power, users_selected, alpha, noise_int, swap_pass, nb_slnr)
        W = (Fr[:, selected_codes] + 1j * Fi[:, selected_codes]) * Scb
        W /= np.maximum(np.linalg.norm(W, axis=0, keepdims=True), np.finfo(float).eps)
        selected[name] = {
            "users_zero_based": selected_users.tolist(),
            "codes_zero_based": selected_codes.tolist(),
            "slnr_score": score,
            "sum_rate_bps_per_hz": calc_sum_rate(H[selected_users], W, noise_w, p_stream_w),
        }
    selected["same_users"] = bool(selected["rram"]["users_zero_based"] == selected["cpu"]["users_zero_based"])
    selected["same_codes"] = bool(selected["rram"]["codes_zero_based"] == selected["cpu"]["codes_zero_based"])
    selected["full_metrics"] = complex_metrics(cpu_full, hw_full)
    selected["weight_only_metrics"] = complex_metrics(cpu_full, rb_full)
    selected["noise_int"] = noise_int
    selected["final_comparison"] = compare_final_selections(
        calc_sum_rate, H, Fr, Fi,
        selected["cpu"]["users_zero_based"], selected["cpu"]["codes_zero_based"],
        selected["rram"]["users_zero_based"], selected["rram"]["codes_zero_based"],
        noise_w, p_stream_w, args.sum_rate_tolerance_pct)
    (out / "04_slnr" / "selection.json").write_text(json.dumps(selected, indent=2), encoding="utf-8")
    write_final_report(out, selected["final_comparison"])
    meta["status"] = "complete"
    meta["board_completed_at"] = datetime.now().isoformat()
    meta["final_resident_codewords"] = [64, 127]
    write_meta()
    print("FINAL_RESULT=" + json.dumps(selected), flush=True)


if __name__ == "__main__":
    main()
