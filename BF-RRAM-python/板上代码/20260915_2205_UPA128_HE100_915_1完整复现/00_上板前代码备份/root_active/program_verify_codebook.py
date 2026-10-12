#!/usr/bin/env python3
"""HE-100 DFT codebook programming and readback verification only.

No MVM, SLNR, user selection, or sum-rate is performed.  Programming is
disabled unless --program is explicitly supplied.
"""

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np


HE100_ROOT = Path("/root/He-100_Demo")
if str(HE100_ROOT) not in sys.path:
    sys.path.insert(0, str(HE100_ROOT))

from He100_sdk.sdk_array_newsystem import SDKArray  # noqa: E402


def mround(x):
    x = np.asarray(x)
    return np.sign(x) * np.floor(np.abs(x) + 0.5)


def quantize_complex(x, bits):
    lim = (1 << (bits - 1)) - 1
    scale = max(np.abs(x.real).max(), np.abs(x.imag).max()) / lim
    real = np.clip(mround(x.real / scale), -lim, lim).astype(np.int8)
    imag = np.clip(mround(x.imag / scale), -lim, lim).astype(np.int8)
    return real, imag, float(scale)


def make_dft_codebook(nt, nc, bits):
    u = -1 + 2 * np.arange(nc) / nc
    f = np.exp(-1j * np.pi * np.arange(nt)[:, None] * u) / np.sqrt(nt)
    return (*quantize_complex(f, bits), u)


def save_matrix(out_dir, name, value):
    np.save(out_dir / f"{name}.npy", value)
    np.savetxt(out_dir / f"{name}.csv", value, fmt="%d", delimiter=",")


def read_repeated(array, addr, repeats, prefix, out_dir):
    reads = []
    for idx in range(repeats):
        value = np.asarray(array.get_weight_int4(addr=addr, verbose=0), dtype=np.int8)
        reads.append(value)
        save_matrix(out_dir, f"{prefix}_actual_read{idx + 1:02d}", value)
    stack = np.stack(reads, axis=0).astype(np.int16)
    # Odd repeat counts make the median an unambiguous majority value.
    voted = np.median(stack, axis=0).astype(np.int8)
    save_matrix(out_dir, f"{prefix}_actual_majority", voted)
    return voted, stack


def verification(target, voted, stack):
    err = voted.astype(np.int16) - target.astype(np.int16)
    exact = voted == target
    stable = np.all(stack == stack[0:1], axis=0)
    values = sorted(set(target.ravel().tolist()) | set(voted.ravel().tolist()))
    confusion = {
        str(t): {str(r): int(np.sum((target == t) & (voted == r))) for r in values}
        for t in values
    }
    return {
        "cells": int(target.size),
        "exact_cells": int(exact.sum()),
        "exact_rate": float(exact.mean()),
        "mismatch_cells": int((~exact).sum()),
        "stable_read_cells": int(stable.sum()),
        "stable_read_rate": float(stable.mean()),
        "mae": float(np.mean(np.abs(err))),
        "max_abs_error": int(np.max(np.abs(err))),
        "target_histogram": {str(v): int(np.sum(target == v)) for v in values},
        "read_histogram": {str(v): int(np.sum(voted == v)) for v in values},
        "confusion_target_to_read": confusion,
    }


def parse_args():
    p = argparse.ArgumentParser(description="Program and verify HE-100 DFT codebook only")
    p.add_argument("--program", action="store_true", help="physically program RRAM")
    p.add_argument("--chip-id", type=int, default=1)
    p.add_argument("--nt", type=int, default=128)
    p.add_argument("--nc", type=int, default=128)
    p.add_argument("--nb-w", type=int, default=2)
    p.add_argument("--prog-cycle", type=int, default=40)
    p.add_argument("--read-repeats", type=int, default=3)
    p.add_argument("--output-root", default="weight_program_experiments")
    return p.parse_args()


def main():
    args = parse_args()
    if args.read_repeats < 1 or args.read_repeats % 2 == 0:
        raise ValueError("--read-repeats must be a positive odd number")
    if 2 * args.nt > 576 or args.nc > 128:
        raise ValueError("Fr/Fi layout exceeds logical RRAM size 576x128")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    mode = "program" if args.program else "read_only"
    out = Path(args.output_root) / f"{stamp}_chip{args.chip_id}_n{args.nt}_w{args.nb_w}_{mode}"
    out.mkdir(parents=True, exist_ok=False)
    conditions_dir = out / "00_conditions"
    target_dir = out / "01_target_set"
    before_dir = out / "02_before_write"
    actual_dir = out / "03_actual_readback"
    compare_dir = out / "04_target_vs_actual"
    for directory in (conditions_dir, target_dir, before_dir, actual_dir, compare_dir):
        directory.mkdir()

    fr, fi, scale, u = make_dft_codebook(args.nt, args.nc, args.nb_w)
    addr_fr = [0, 0, args.nt, args.nc]
    addr_fi = [args.nt, 0, args.nt, args.nc]
    save_matrix(target_dir, "Fr_target_set", fr)
    save_matrix(target_dir, "Fi_target_set", fi)
    np.save(target_dir / "u.npy", u)
    np.savetxt(target_dir / "u.csv", u, fmt="%.17g", delimiter=",")

    script_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    meta = {
        "status": "started",
        "mode": mode,
        "script_sha256": script_hash,
        "chip_id": args.chip_id,
        "nt": args.nt,
        "nc": args.nc,
        "nb_w": args.nb_w,
        "scale": scale,
        "prog_cycle": args.prog_cycle,
        "read_repeats": args.read_repeats,
        "addr_fr": addr_fr,
        "addr_fi": addr_fi,
        "physical_interface": "int4 [-8,7]",
        "logical_to_sdk_target": "target_adc = q + 8; -1/0/+1 -> 7/8/9",
        "logical_cell": "2T2R differential conductance",
        "effective_weight": "proportional to G_POS - G_NEG",
        "sdk_weight_read_conditions": {
            "integration_time": 63,
            "wl_pre": 40,
            "wl_after": 80,
            "ctrl_delay": 1,
            "acc_times": 1,
        },
        "programming_note": "BlockProgram electrical pulse details are controlled by libBaseApi.so/FPGA; Python exposes prog_cycle only",
        "started_at": datetime.now().isoformat(),
    }
    (conditions_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (conditions_dir / "script_sha256.txt").write_text(script_hash + "\n", encoding="ascii")

    print(json.dumps(meta, indent=2), flush=True)
    print("Connecting SDKArray...", flush=True)
    array = SDKArray(args.chip_id)

    # Always preserve the pre-existing state before any optional programming.
    before_fr = np.asarray(array.get_weight_int4(addr=addr_fr, verbose=0), dtype=np.int8)
    before_fi = np.asarray(array.get_weight_int4(addr=addr_fi, verbose=0), dtype=np.int8)
    save_matrix(before_dir, "Fr_before_write", before_fr)
    save_matrix(before_dir, "Fi_before_write", before_fi)

    map_rate = {}
    if args.program:
        print("Programming Fr once...", flush=True)
        t0 = time.time()
        map_rate["Fr"] = array.set_weight_int4(
            weight=fr, addr=addr_fr, prog_cycle=args.prog_cycle,
            verbose=0, return_log=1)
        map_rate["Fr_seconds"] = time.time() - t0

        print("Programming Fi once...", flush=True)
        t0 = time.time()
        map_rate["Fi"] = array.set_weight_int4(
            weight=fi, addr=addr_fi, prog_cycle=args.prog_cycle,
            verbose=0, return_log=1)
        map_rate["Fi_seconds"] = time.time() - t0
    else:
        print("READ-ONLY: --program not supplied; RRAM was not modified.", flush=True)

    print(f"Reading each region {args.read_repeats} times...", flush=True)
    fr_voted, fr_stack = read_repeated(array, addr_fr, args.read_repeats, "Fr", actual_dir)
    fi_voted, fi_stack = read_repeated(array, addr_fi, args.read_repeats, "Fi", actual_dir)
    report = {
        "mapping_sdk": map_rate,
        "Fr": verification(fr, fr_voted, fr_stack),
        "Fi": verification(fi, fi_voted, fi_stack),
    }
    for prefix, target, voted in (("Fr", fr, fr_voted), ("Fi", fi, fi_voted)):
        rows, cols = np.nonzero(voted != target)
        mismatch = np.column_stack((
            rows,
            cols,
            target[rows, cols].astype(np.int16),
            voted[rows, cols].astype(np.int16),
            (voted[rows, cols].astype(np.int16) - target[rows, cols].astype(np.int16)),
        ))
        np.savetxt(
            compare_dir / f"{prefix}_mismatch_only.csv", mismatch, fmt="%d", delimiter=",",
            header="row,col,target,read,error", comments="")
        all_rows, all_cols = np.indices(target.shape)
        stable = np.all((fr_stack if prefix == "Fr" else fi_stack) ==
                        (fr_stack if prefix == "Fr" else fi_stack)[0:1], axis=0)
        comparison = np.column_stack((
            all_rows.ravel(), all_cols.ravel(), target.ravel(), voted.ravel(),
            (voted.astype(np.int16) - target.astype(np.int16)).ravel(), stable.ravel().astype(np.int8)))
        np.savetxt(
            compare_dir / f"{prefix}_all_cells_target_vs_actual.csv", comparison,
            fmt="%d", delimiter=",", header="row,col,target_set,actual_majority,error,read_stable",
            comments="")
    report["combined"] = {
        "cells": report["Fr"]["cells"] + report["Fi"]["cells"],
        "exact_cells": report["Fr"]["exact_cells"] + report["Fi"]["exact_cells"],
    }
    report["combined"]["exact_rate"] = (
        report["combined"]["exact_cells"] / report["combined"]["cells"])
    report["combined"]["pass_exact"] = report["combined"]["exact_rate"] == 1.0
    (compare_dir / "verification.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    meta["status"] = "complete"
    meta["completed_at"] = datetime.now().isoformat()
    meta["combined_exact_rate"] = report["combined"]["exact_rate"]
    meta["pass_exact"] = report["combined"]["pass_exact"]
    (conditions_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    summary = (
        "# 阶段1：设定权重与实际读回权重对照\n\n"
        f"- 实验目录：`{out.name}`\n"
        f"- 模式：`{mode}`；chip_id={args.chip_id}；Nt/Nc={args.nt}/{args.nc}；"
        f"Nb_w={args.nb_w}；prog_cycle={args.prog_cycle}\n"
        f"- Fr 精确一致率：{report['Fr']['exact_rate']:.6%}\n"
        f"- Fi 精确一致率：{report['Fi']['exact_rate']:.6%}\n"
        f"- 合并精确一致率：{report['combined']['exact_rate']:.6%}\n"
        f"- 是否达到逐单元完全一致：{report['combined']['pass_exact']}\n\n"
        "`01_target_set` 是程序要求写入的逻辑 int4 权重；"
        "`03_actual_readback` 是写后通过 ADC/SDK 解码得到的实际逻辑权重；"
        "`04_target_vs_actual` 提供全部单元和仅错误单元两类 CSV 对照。\n")
    (out / "README.md").write_text(summary, encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)
    print(f"OUTPUT_DIR={out.resolve()}", flush=True)


if __name__ == "__main__":
    main()
