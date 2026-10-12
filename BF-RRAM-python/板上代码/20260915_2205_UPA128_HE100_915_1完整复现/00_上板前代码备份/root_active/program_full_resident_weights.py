"""Program and verify all four endpoint-pair codebook regions on HE-100."""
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
from adaptive_slnr_refine import save_array
from He100_sdk.sdk_array_newsystem import SDKArray


DEFAULT_SOURCE = ROOT / "beamforming/full_pipeline/20260911_041250_256326_endpoint_full128"
ADDR = {
    "Fr0": [0, 0, 128, 128], "Fi0": [128, 0, 128, 128],
    "Fr1": [256, 0, 128, 128], "Fi1": [384, 0, 128, 128],
}
FILES = {
    "Fr0": "Fr_codes0_63_endpoint.npy",
    "Fi0": "Fi_codes0_63_endpoint.npy",
    "Fr1": "Fr_codes64_127_endpoint.npy",
    "Fi1": "Fi_codes64_127_endpoint.npy",
}


def metrics(target, actual):
    target_diff = target[:, 0::2].astype(np.int16) - target[:, 1::2].astype(np.int16)
    actual_diff = actual[:, 0::2].astype(np.int16) - actual[:, 1::2].astype(np.int16)
    return {
        "cell_error_rate": float(np.mean(actual != target)),
        "pair_error_rate": float(np.mean(actual_diff != target_diff)),
        "mean_absolute_cell_code_error": float(np.mean(np.abs(
            actual.astype(np.int16) - target.astype(np.int16)))),
        "mean_absolute_pair_difference_error": float(np.mean(np.abs(
            actual_diff - target_diff))),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-run", default=str(DEFAULT_SOURCE))
    ap.add_argument("--prog-cycle", type=int, default=480)
    ap.add_argument("--readback-count", type=int, default=3)
    ap.add_argument("--max-pair-error-rate", type=float, default=0.10)
    ap.add_argument("--execute", action="store_true")
    args = ap.parse_args()
    if min(args.prog_cycle, args.readback_count) < 1:
        ap.error("program cycle and readback count must be positive")
    source = Path(args.source_run).resolve()
    targets = {key: np.load(source / "01_weights" / name).astype(np.int8)
               for key, name in FILES.items()}
    for key, target in targets.items():
        if target.shape != (128, 128):
            raise RuntimeError("%s target shape is %s" % (key, target.shape))
    if not args.execute:
        print("DRY_RUN_PASS regions=%s prog_cycle=%d" %
              (sorted(ADDR), args.prog_cycle))
        return

    out = (ROOT / "beamforming/results/01_weight" /
           (datetime.now().strftime("%Y%m%d_%H%M%S_%f") +
            "_full_resident_program_c%d" % args.prog_cycle))
    for name in ("00_conditions", "01_target", "02_before", "03_readback", "04_compare"):
        (out / name).mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, out / "00_conditions/script.py")
    metadata = {
        "status": "started", "started_at": datetime.now().isoformat(),
        "chip_id": 1, "source_run": str(source),
        "layout": ADDR, "prog_cycle": args.prog_cycle,
        "readback_count": args.readback_count,
        "maximum_pair_error_rate_for_pass": args.max_pair_error_rate,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    def write_meta():
        (out / "00_conditions/metadata.json").write_text(
            json.dumps(metadata, indent=2), encoding="utf-8")
    write_meta()
    print("OUTPUT_DIR=" + str(out), flush=True)
    array = SDKArray(1, adc_cal_en=0)
    report = {}
    for key in ("Fr0", "Fi0", "Fr1", "Fi1"):
        target = targets[key]
        save_array(out / "01_target", key + "_target", target, True)
        before = np.asarray(
            array.get_weight_int4(addr=ADDR[key], verbose=0), dtype=np.int8)
        save_array(out / "02_before", key + "_before", before, True)
        print("PROGRAM_START %s addr=%s cycle=%d" %
              (key, ADDR[key], args.prog_cycle), flush=True)
        started = time.time()
        mapping_result = array.set_weight_int4(
            target, addr=ADDR[key], prog_cycle=args.prog_cycle, verbose=0)
        elapsed = time.time() - started
        reads, read_reports = [], []
        for index in range(1, args.readback_count + 1):
            actual = np.asarray(
                array.get_weight_int4(addr=ADDR[key], verbose=0), dtype=np.int8)
            reads.append(actual)
            item = metrics(target, actual)
            item["read_index"] = index
            read_reports.append(item)
            save_array(out / "03_readback", "%s_read%02d" % (key, index), actual, True)
        median = np.rint(np.median(np.stack(reads), axis=0)).astype(np.int8)
        save_array(out / "03_readback", key + "_median", median, True)
        report[key] = {
            "address": ADDR[key], "program_seconds": elapsed,
            "mapping_result_repr": repr(mapping_result),
            "before": metrics(target, before),
            "reads": read_reports, "median": metrics(target, median),
        }
        (out / "04_compare/report.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8")
        print("PROGRAM_RESULT=" + json.dumps({key: report[key]}), flush=True)

    worst = max(item["median"]["pair_error_rate"] for item in report.values())
    final = {
        "status": "PASS" if worst <= args.max_pair_error_rate else "FAIL",
        "worst_median_pair_error_rate": worst,
        "maximum_pair_error_rate_for_pass": args.max_pair_error_rate,
        "regions": report,
    }
    (out / "04_compare/final_result.json").write_text(
        json.dumps(final, indent=2), encoding="utf-8")
    metadata["status"] = "complete"
    metadata["completed_at"] = datetime.now().isoformat()
    metadata["final_result"] = final["status"]
    write_meta()
    print("FINAL_RESULT=" + json.dumps(final), flush=True)


if __name__ == "__main__":
    main()
