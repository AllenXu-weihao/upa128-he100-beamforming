#!/usr/bin/env python
"""12-panel CIM characterization. Random ternary tile, not a codebook.

Default: print the call budget and write nothing.
--execute programs the array. ROW_CHUNK is frozen inside SDK calls.
"""
from __future__ import print_function

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import config
from encode import (
    apply_gain, correlation, encode_endpoint, fit_gain, nrmse,
    random_ternary, weight_metrics,
)


def log(msg):
    print(msg, flush=True)


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def save(folder, name, value):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(value)
    np.save(folder / (name + ".npy"), arr)
    if arr.ndim <= 2 and not np.iscomplexobj(arr) and arr.size <= 20000:
        np.savetxt(folder / (name + ".csv"), arr, delimiter=",", fmt="%.12g")


def connect_sdk():
    for extra in ("/root/He-100_Demo", str(config.ROOT / "板上代码" /
                  "20260915_2205_UPA128_HE100_915_1完整复现" /
                  "00_上板前代码备份")):
        if extra not in sys.path:
            sys.path.insert(0, extra)
    from He100_sdk.sdk_array_newsystem import SDKArray
    return SDKArray(config.CHIP_ID, adc_cal_en=config.ADC_CAL_EN)


def make_inputs(nvec, rows, peak, rng, extras=True):
    x = rng.randint(-peak, peak + 1, size=(nvec, rows)).astype(np.int8)
    if extras and nvec >= 3:
        x[0] = 0
        x[1] = peak
        x[2] = -peak
    return x


def segmented_calculate(sdk, x, addr, it_time, chunk, ret_mode, antipodal=False):
    row0, col0, rows, cols = [int(v) for v in addr]
    q = np.ascontiguousarray(x, dtype=np.int8)
    acc = np.zeros((len(q), cols // 2), dtype=np.float64)
    raw_parts = []
    n_calls = 0
    for start in range(0, rows, chunk):
        height = min(chunk, rows - start)
        part = q[:, start:start + height]
        yp = np.asarray(sdk.calculate(
            part, addr=[row0 + start, col0, height, cols],
            it_time=it_time, data_type=config.DATA_TYPE,
            expand_mode=config.EXPAND_MODE, ret_mode=ret_mode), dtype=np.float64)
        n_calls += 1
        if ret_mode == 1:
            raw_parts.append(yp)
            continue
        dp = yp[:, 0::2] - yp[:, 1::2]
        if antipodal:
            yn = np.asarray(sdk.calculate(
                -part, addr=[row0 + start, col0, height, cols],
                it_time=it_time, data_type=config.DATA_TYPE,
                expand_mode=config.EXPAND_MODE, ret_mode=0), dtype=np.float64)
            n_calls += 1
            acc += 0.5 * (dp - (yn[:, 0::2] - yn[:, 1::2]))
        else:
            acc += dp
    if ret_mode == 1:
        return np.concatenate([p.ravel() for p in raw_parts]), n_calls, raw_parts
    return acc, n_calls, None


def phase_a(sdk, out, rng, no_program):
    folder = out / "01_program"
    q = random_ternary(config.ROWS, config.PAIRS, rng)
    target = encode_endpoint(q)
    save(folder, "target_ternary", q)
    save(folder, "target_endpoint", target)
    before = np.asarray(sdk.get_weight_int4(addr=config.ADDR, verbose=0), dtype=np.int8)
    save(folder, "before", before)
    if not no_program:
        log("A  set_weight_int4 addr=%s prog_cycle=%d" % (config.ADDR, config.PROG_CYCLE))
        sdk.set_weight_int4(weight=target, addr=config.ADDR,
                            prog_cycle=config.PROG_CYCLE, verbose=0)
    reads = []
    for i in range(config.READBACKS):
        read = np.asarray(sdk.get_weight_int4(addr=config.ADDR, verbose=0), dtype=np.int8)
        reads.append(read)
        save(folder, "read_%02d" % (i + 1), read)
    median = np.median(np.stack(reads).astype(np.int16), axis=0).astype(np.int8)
    save(folder, "readback_median", median)
    metrics = weight_metrics(median, q)
    payload = {k: v for k, v in metrics.items()
               if k not in ("difference", "continuous", "error", "decoded")}
    save(folder, "pair_difference", metrics["difference"])
    save(folder, "continuous_weight", metrics["continuous"])
    save(folder, "weight_error", metrics["error"])
    write_json(folder / "metrics.json", payload)
    log("A  logical=%.4f  NRMSE=%.4f" % (
        payload["logical_correct_rate"], payload["continuous_nrmse"]))
    return q, median


def load_resident_q(out):
    folder = out / "01_program"
    return np.load(folder / "target_ternary.npy"), np.load(folder / "readback_median.npy")


def phase_b(sdk, out, rng, q, readback):
    folder = out / "02_window"
    folder.mkdir(parents=True, exist_ok=True)
    probe_w = q.astype(np.float64)[:config.PROBE_ROWS, :config.PROBE_COLS // 2]
    chunk = config.ROW_CHUNK
    n_calc = 0
    x_it = make_inputs(config.IT_NVEC, config.PROBE_ROWS, config.OPERATING["peak"], rng)
    save(folder, "it_input", x_it)
    gold = x_it.astype(np.float64) @ probe_w
    it_rows = []
    for it_time in config.IT_TIMES:
        reps = []
        for _ in range(config.IT_REPEATS):
            y, n, _ = segmented_calculate(
                sdk, x_it, config.PROBE_ADDR, it_time, chunk, 0)
            n_calc += n
            reps.append(y)
        mean_y = np.mean(reps, axis=0)
        tr, va = slice(0, 16), slice(16, 32)
        slope, intercept = fit_gain(mean_y[tr], gold[tr])
        pred = apply_gain(mean_y[va], slope, intercept)
        it_rows.append({
            "it_time": it_time, "slope": slope, "intercept": intercept,
            "val_nrmse": nrmse(gold[va], pred),
            "val_rmse": float(np.sqrt(np.mean(np.square(pred - gold[va])))),
            "pearson_r": correlation(gold[va], pred),
            "repeat_std": float(np.mean(np.std(reps, axis=0))),
        })
        log("B1 it=%d r=%.4f NRMSE=%.4f" % (
            it_time, it_rows[-1]["pearson_r"], it_rows[-1]["val_nrmse"]))
    write_json(folder / "it_sweep.json", it_rows)
    write_json(folder / "phase_b_calls.json", {"calculate": n_calc})
    return n_calc


def phase_c(sdk, out, rng, q, readback):
    folder = out / "03_mvm"
    w = q.astype(np.float64)
    x_train = make_inputs(config.MVM_TRAIN, config.ROWS, config.OPERATING["peak"], rng)
    x_val = make_inputs(config.MVM_VAL, config.ROWS, config.OPERATING["peak"], rng)
    save(folder, "x_train", x_train)
    save(folder, "x_val", x_val)
    gold_train = x_train.astype(np.float64) @ w
    gold_val = x_val.astype(np.float64) @ w
    save(folder, "gold_train", gold_train)
    save(folder, "gold_val", gold_val)
    n_calc = 0
    it_time = config.OPERATING["it_time"]
    chunk = config.ROW_CHUNK

    def mean_mvm(x, antipodal, repeats):
        nonlocal n_calc
        reps = []
        for _ in range(repeats):
            y, n, _ = segmented_calculate(
                sdk, x, config.ADDR, it_time, chunk, 0, antipodal=antipodal)
            n_calc += n
            reps.append(y)
        return np.mean(reps, axis=0), np.stack(reps)

    y_train, _ = mean_mvm(x_train, True, config.MVM_REPEATS_ANTI)
    y_val_anti, reps_anti = mean_mvm(x_val, True, config.MVM_REPEATS_ANTI)
    save(folder, "y_train_anti", y_train)
    save(folder, "y_val_anti", y_val_anti)
    save(folder, "y_val_anti_repeats", reps_anti)
    slope, intercept = fit_gain(y_train, gold_train)
    pred_anti = apply_gain(y_val_anti, slope, intercept)
    residual = pred_anti - gold_val
    save(folder, "pred_val_anti", pred_anti)
    save(folder, "residual_val_anti", residual)
    report = {
        "slope": slope, "intercept": intercept,
        "gold": "X @ random ternary target, not get_weight_int4",
        "val_nrmse_antipodal": nrmse(gold_val, pred_anti),
        "pearson_r_antipodal": correlation(gold_val, pred_anti),
        "repeat_std_antipodal": float(np.mean(np.std(reps_anti, axis=0))),
        "calculate": n_calc,
    }
    write_json(folder / "report.json", report)
    log("C  anti NRMSE=%.4f  r=%.4f  calls=%d" % (
        report["val_nrmse_antipodal"], report["pearson_r_antipodal"], n_calc))
    return n_calc


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--no-program", action="store_true")
    parser.add_argument("--phase", choices=("all", "A", "B", "C"), default="all")
    parser.add_argument("--output-root", type=Path, default=None)
    parser.add_argument("--resume", type=Path, default=None)
    args = parser.parse_args()
    budget = config.calculate_budget()
    log(json.dumps(budget, indent=2))
    if not args.execute:
        log("DRY-RUN: no SDK, no write. Re-run with --execute to program.")
        return 0
    if args.resume:
        out = args.resume
    else:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        root = args.output_root or (config.ROOT / "experiments" / "cim_char_12panel")
        out = Path(root) / ("%s_chip%d_r%dc%d_c%d" % (
            stamp, config.CHIP_ID, config.ROWS, config.COLS, config.PROG_CYCLE))
        out.mkdir(parents=True, exist_ok=False)
    log("OUTPUT_DIR=" + str(out))
    write_json(out / "00_conditions" / "budget.json", budget)
    write_json(out / "00_conditions" / "metadata.json", {
        "chip_id": config.CHIP_ID, "addr": config.ADDR,
        "prog_cycle": config.PROG_CYCLE, "operating": config.OPERATING,
        "row_chunk_frozen": config.ROW_CHUNK,
        "adc_cal_en": config.ADC_CAL_EN, "seed": config.SEED,
        "no_program": bool(args.no_program), "phase": args.phase,
        "started_at": datetime.now().isoformat(),
        "note": "64x64 pairs (addr [0,0,64,128]), random ternary, one write",
    })
    rng = np.random.RandomState(config.SEED)
    try:
        sdk = connect_sdk()
    except TypeError:
        log("SDK lock held (/tmp/elememreram.lock). Stop the other python and retry.")
        return 1
    q = readback = None
    if args.phase in ("all", "A"):
        q, readback = phase_a(sdk, out, rng, args.no_program)
    if args.phase in ("all", "B", "C") and q is None:
        q, readback = load_resident_q(out)
    if args.phase in ("all", "B"):
        phase_b(sdk, out, rng, q, readback)
    if args.phase in ("all", "C"):
        phase_c(sdk, out, rng, q, readback)
    log("DONE " + str(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
