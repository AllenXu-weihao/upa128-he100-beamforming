"""Backfill final Sum-rate reports from saved experiments; no hardware access."""
import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path("/root/He-100_Demo/Simple_MVM/boshushuxing")
sys.path[:0] = [str(ROOT), "/root/He-100_Demo"]
from BF_Memristor import calc_sum_rate
from experiment_reporting import compare_final_selections, write_final_report


def selection_fields(item):
    users = item.get("users_zero_based", item.get("users"))
    codes = item.get("codes_zero_based", item.get("codes"))
    if users is None or codes is None:
        raise KeyError("selection JSON must contain users/codes")
    return users, codes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-run", required=True)
    ap.add_argument("--candidate-json", required=True)
    ap.add_argument("--candidate-section", default="")
    ap.add_argument("--label", required=True)
    ap.add_argument("--output-dir", default="")
    ap.add_argument("--sum-rate-tolerance-pct", type=float, default=5.0)
    args = ap.parse_args()

    source = Path(args.source_run).resolve()
    candidate_path = Path(args.candidate_json).resolve()
    source_selection_path = source / "04_slnr" / "selection.json"
    source_selection = json.loads(source_selection_path.read_text())
    candidate_payload = json.loads(candidate_path.read_text())
    candidate = (candidate_payload[args.candidate_section]
                 if args.candidate_section else candidate_payload)
    cpu_users, cpu_codes = selection_fields(source_selection["cpu"])
    rram_users, rram_codes = selection_fields(candidate)

    h_float = np.load(source / "03_mvm" / "H_float.npy")
    fr = np.load(source / "01_weights" / "Fr_ternary_full.npy")
    fi = np.load(source / "01_weights" / "Fi_ternary_full.npy")
    p_stream_w = 10 ** ((30 - 30) / 10) / 8
    noise_w = 10 ** (((-174 + 10 * np.log10(20e6) + 9) - 30) / 10)
    report = compare_final_selections(
        calc_sum_rate, h_float, fr, fi,
        cpu_users, cpu_codes, rram_users, rram_codes,
        noise_w, p_stream_w, args.sum_rate_tolerance_pct)
    report.update({
        "label": args.label,
        "source_run": str(source),
        "candidate_json": str(candidate_path),
        "candidate_section": args.candidate_section or None,
        "cpu_users": list(cpu_users), "cpu_codes": list(cpu_codes),
        "rram_users": list(rram_users), "rram_codes": list(rram_codes),
        "backfilled_without_hardware_rerun": True,
    })
    out = (Path(args.output_dir).resolve() if args.output_dir else
           ROOT / "beamforming" / "results" / "00_backfilled" /
           (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_" + args.label))
    out.mkdir(parents=True, exist_ok=bool(args.output_dir))
    shutil.copy2(source_selection_path, out / "source_cpu_selection.json")
    shutil.copy2(candidate_path, out / "candidate_selection.json")
    write_final_report(out, report)
    (out / "provenance.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("OUTPUT_DIR=" + str(out))
    print("FINAL_RESULT=" + json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
