"""Count IMP Stage-2 work against Stage-1 and the current divider FPGA."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from imp_s2 import ImpScheduler, divider_ref_ops, stage1_ops  # noqa: E402


def synthetic_power(b=16, nc=128, seed=20260916):
    rng = np.random.default_rng(seed)
    p = np.zeros((b, nc), dtype=object)
    for u in range(b):
        peak_col = int(rng.integers(0, nc))
        peak = int(rng.integers(800, 4000))
        for c in range(nc):
            d = min(abs(c - peak_col), nc - abs(c - peak_col))
            val = peak >> min(d, 12)
            if d > 8:
                val = int(rng.integers(0, 8))
            p[u, c] = val
    noise = 3
    return p, noise


def limb_muls(stats):
    return int(stats["ratio_comparisons"]) * 2


def main():
    p, noise = synthetic_power()
    s1 = stage1_ops()
    div = divider_ref_ops()

    exact = ImpScheduler(top_c=None, swap_m=None, score_frac=8, log_lut_bits=6)
    u_e, c_e, sc_e = exact.run(p, noise)

    approx = ImpScheduler(top_c=8, swap_m=3, score_frac=8, log_lut_bits=6)
    u_a, c_a, sc_a = approx.run(p, noise)

    print("=== Stage-1 ===")
    for k, v in s1.items():
        print(f"  {k:32s} {v}")
    print("=== Current FPGA Stage-2 (divider gold) ===")
    for k, v in div.items():
        print(f"  {k:32s} {v}")
    print("=== IMP exact (C=Nc, M=B-K) ===")
    print(f"  users {u_e.tolist()}  codes {c_e.tolist()}  score {sc_e}")
    for k, v in exact.stats.items():
        print(f"  {k:32s} {v}")
    print(f"  {'16x16_equiv_muls':32s} {limb_muls(exact.stats)}")
    print("=== IMP FPGA target Top-8 / M=3 ===")
    print(f"  users {u_a.tolist()}  codes {c_a.tolist()}  score {sc_a}")
    for k, v in approx.stats.items():
        print(f"  {k:32s} {v}")
    print(f"  {'16x16_equiv_muls':32s} {limb_muls(approx.stats)}")

    print("=== Ratios vs Stage-1 real 8x4 muls ===")
    s1m = s1["current_fpga_real_8x4_mul"]
    print(f"  current S2 restoring divs / S1 muls = {div['restoring_divs']/s1m:.4f}")
    print(f"  IMP exact 16x16 muls / S1 muls     = {limb_muls(exact.stats)/s1m:.4f}")
    print(f"  IMP Top8/M3 16x16 muls / S1 muls   = {limb_muls(approx.stats)/s1m:.4f}")
    print(f"  IMP exact visits / S1 CMACs        = {exact.stats['candidates_visited']/s1['complex_mac']:.4f}")
    print(f"  IMP Top8/M3 visits / S1 CMACs      = {approx.stats['candidates_visited']/s1['complex_mac']:.4f}")
    def fpga_cycles(st, ncol=8):
        # 1 cross-product / cycle + 8-wide colsum + alpha mask scan
        return (
            st["candidates_visited"]
            + st["bound_candidates_visited"]
            + (st["colsum_addsub"] + ncol - 1) // ncol
            + (st["alpha_mask_scans"] + ncol - 1) // ncol
            + st["log_lut_reads"]
        )

    print("=== Parallel FPGA cycle model (Top-8/M=3) ===")
    # Bit-true: 8-col parallel, 8 users serial per pick, 8 picks, 8 score
    cyc_assign = 8 * 8 + 8  # 72
    cyc_bound = 8            # 8 users x 8 cols in 8 cycles (reuse scan8)
    cyc_colsum8 = 128 // 8   # 16, 8-wide BRAM update of full colsum
    cyc_alpha8 = 128 // 8    # 16, full-row alpha (gold match)
    n_pos = 8
    n_m = 3
    # Sequential M=3, sequential positions (greedy dependence)
    cyc_s2_seq_m = cyc_assign + n_pos * n_m * (cyc_colsum8 + cyc_bound + cyc_assign + cyc_alpha8)
    # Parallel M=3 (3 tiny engines on scratchpad, 3 colsum copies)
    cyc_s2_par_m = cyc_assign + n_pos * (cyc_colsum8 + cyc_bound + cyc_assign + cyc_alpha8)
    # Bound prune ~22/25 from eval: skip assign+alpha on pruned trials
    prune_frac = 22 / 24 if 24 else 0
    cyc_s2_par_m_prune = cyc_assign + n_pos * (
        cyc_colsum8 + cyc_bound + (1 - 22 / 24) * (cyc_assign + cyc_alpha8)
    )
    print(f"  one assignment (8col x 8user)      {cyc_assign}")
    print(f"  M serial, no prune                 {cyc_s2_seq_m}")
    print(f"  M=3 parallel, no prune             {cyc_s2_par_m}")
    print(f"  M=3 parallel, typical prune        {int(cyc_s2_par_m_prune)}")
    print(f"  S1 MAC+unload                      {s1['current_fpga_s1_mac_cycles']+s1['current_fpga_s1_unload_cycles']}")
    print(f"  DSP per scan8 (15 cmp x 2 mul)     {15*2}")
    print(f"  DSP if 3-way assign                {15*2*3}")


if __name__ == "__main__":
    main()
