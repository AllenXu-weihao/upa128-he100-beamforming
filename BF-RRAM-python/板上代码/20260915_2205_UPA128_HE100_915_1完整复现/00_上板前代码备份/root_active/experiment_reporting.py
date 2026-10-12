"""Common final-result reporting for HE-100 beamforming experiments.

Pair agreement is retained as a diagnostic.  The primary acceptance criterion is
the relative Sum-rate error against the CPU-gold selection.
"""
import csv
import json
from pathlib import Path

import numpy as np


DEFAULT_SUM_RATE_TOLERANCE_PCT = 5.0


def normalized_beamformer(fr, fi, codes):
    """Build unit-norm complex beam columns selected from ternary Fr/Fi."""
    codes = np.asarray(codes, dtype=int)
    raw = np.asarray(fr)[:, codes] + 1j * np.asarray(fi)[:, codes]
    denom = np.maximum(
        np.linalg.norm(raw, axis=0, keepdims=True), np.finfo(float).eps)
    return raw / denom


def selection_sum_rate(calc_sum_rate, h_float, fr, fi, users, codes,
                       noise_w, p_stream_w):
    users = np.asarray(users, dtype=int)
    w = normalized_beamformer(fr, fi, codes)
    return float(calc_sum_rate(
        np.asarray(h_float)[users], w, noise_w, p_stream_w))


def compare_final_selections(calc_sum_rate, h_float, fr, fi,
                             cpu_users, cpu_codes,
                             rram_users, rram_codes,
                             noise_w, p_stream_w,
                             tolerance_pct=DEFAULT_SUM_RATE_TOLERANCE_PCT):
    """Compare CPU and RRAM selections using Sum-rate as the primary metric."""
    cpu_users = np.asarray(cpu_users, dtype=int)
    cpu_codes = np.asarray(cpu_codes, dtype=int)
    rram_users = np.asarray(rram_users, dtype=int)
    rram_codes = np.asarray(rram_codes, dtype=int)
    cpu_rate = selection_sum_rate(
        calc_sum_rate, h_float, fr, fi, cpu_users, cpu_codes,
        noise_w, p_stream_w)
    rram_rate = selection_sum_rate(
        calc_sum_rate, h_float, fr, fi, rram_users, rram_codes,
        noise_w, p_stream_w)
    signed_error = rram_rate - cpu_rate
    abs_error = abs(signed_error)
    denominator = max(abs(cpu_rate), 1e-12)
    signed_error_pct = 100.0 * signed_error / denominator
    relative_error_pct = 100.0 * abs_error / denominator
    degradation_pct = max(0.0, -signed_error_pct)
    cpu_pairs = set(zip(cpu_users.tolist(), cpu_codes.tolist()))
    rram_pairs = set(zip(rram_users.tolist(), rram_codes.tolist()))
    overlap = len(cpu_pairs & rram_pairs)
    pair_total = len(cpu_pairs)
    close_to_gold = bool(relative_error_pct <= float(tolerance_pct))
    performance_pass = bool(degradation_pct <= float(tolerance_pct))
    return {
        "primary_metric": "sum_rate_bps_per_hz",
        "cpu_gold_sum_rate_bps_per_hz": cpu_rate,
        "rram_sum_rate_bps_per_hz": rram_rate,
        "sum_rate_signed_error_bps_per_hz": signed_error,
        "sum_rate_absolute_error_bps_per_hz": abs_error,
        "sum_rate_signed_error_pct": signed_error_pct,
        "sum_rate_relative_error_pct": relative_error_pct,
        "sum_rate_degradation_pct": degradation_pct,
        "sum_rate_tolerance_pct": float(tolerance_pct),
        "sum_rate_close_to_gold": close_to_gold,
        "sum_rate_performance_pass": performance_pass,
        "sum_rate_pass": performance_pass,
        "final_acceptance": "PASS" if performance_pass else "FAIL",
        "final_acceptance_basis": "sum_rate_degradation_not_over_tolerance",
        "pair_overlap": overlap,
        "pair_total": pair_total,
        "exact_pair_match": bool(cpu_pairs == rram_pairs),
        "pair_match_role": "diagnostic_only_not_final_acceptance",
    }


def write_final_report(run_dir, report):
    """Save machine-readable and human-readable final reports."""
    final_dir = Path(run_dir) / "05_final_results"
    final_dir.mkdir(parents=True, exist_ok=True)
    (final_dir / "final_comparison.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    fields = [
        "final_acceptance", "sum_rate_pass",
        "cpu_gold_sum_rate_bps_per_hz", "rram_sum_rate_bps_per_hz",
        "sum_rate_signed_error_bps_per_hz",
        "sum_rate_absolute_error_bps_per_hz",
        "sum_rate_signed_error_pct", "sum_rate_relative_error_pct",
        "sum_rate_degradation_pct", "sum_rate_tolerance_pct",
        "sum_rate_close_to_gold", "sum_rate_performance_pass",
        "pair_overlap", "pair_total", "exact_pair_match",
    ]
    with (final_dir / "final_comparison.csv").open(
            "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow({name: report[name] for name in fields})

    text = """# 最终验收结果

- 最终判定：`{final_acceptance}`
- 主验收指标：Sum-rate
- CPU 金标 Sum-rate：`{cpu_gold_sum_rate_bps_per_hz:.10g} bit/s/Hz`
- RRAM 选择 Sum-rate：`{rram_sum_rate_bps_per_hz:.10g} bit/s/Hz`
- Sum-rate 绝对误差：`{sum_rate_absolute_error_bps_per_hz:.10g} bit/s/Hz`
- Sum-rate 有符号相对差：`{sum_rate_signed_error_pct:.6g}%`（正数表示 RRAM 更高）
- 与 CPU 金标的绝对相对差：`{sum_rate_relative_error_pct:.6g}%`
- 相对 CPU 的性能下降：`{sum_rate_degradation_pct:.6g}%`
- 允许最大性能下降：`{sum_rate_tolerance_pct:.6g}%`
- 是否接近 CPU 金标：`{sum_rate_close_to_gold}`
- 是否满足性能保持标准：`{sum_rate_performance_pass}`
- CPU/RRAM 配对重合：`{pair_overlap}/{pair_total}`
- 配对完全一致：`{exact_pair_match}`

说明：配对重合数只用于定位 SLNR 判决差异。即使 8 组配对不完全一致，
最终通过标准是 RRAM Sum-rate 相对 CPU 金标的下降不超过阈值。若 RRAM
Sum-rate 高于 CPU 金标，性能下降记为 0，同时仍单独报告绝对差，不能把
“性能更高”误判为失败。
""".format(**report)
    (final_dir / "README_最终验收.md").write_text(text, encoding="utf-8")
    return final_dir
