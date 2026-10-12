"""FPGA-oriented gold for UPA128_IMP Stage-2.

Matches MATLAB local functions:
  fixed_slnr_swap_select_imp / _approx
  assign_codes_streaming / stream_best_fraction
  strict_assignment_upper_bound
  compare_unsigned_fractions (exact 26-bit limbs; no float shortcut)
  log2_one_plus_fraction_q / fixed_log2_q

The divider reference assign_fixed_codes_ref is kept only as a complexity
baseline. RTL must implement the IMP path (cross-product + log2 ROM).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np


B_DEFAULT = 16
K_DEFAULT = 8
NC_DEFAULT = 128
ALPHA_DEFAULT = 0.95
MIN_REL_POWER = 0.25
SWAP_PASS = 1
SCORE_FRAC = 20
LOG_LUT_BITS = 10
TOP_C_FPGA = 8
SWAP_M_FPGA = 3


def _empty_stats() -> Dict[str, int]:
    return {
        "divisions": 0,
        "reference_assignments": 0,
        "reference_divisions": 0,
        "assignments_evaluated": 0,
        "assignment_bound_prunes": 0,
        "candidates_visited": 0,
        "bound_candidates_visited": 0,
        "ratio_comparisons": 0,
        "ratio_bound_stops": 0,
        "log_lut_reads": 0,
        "colsum_addsub": 0,
        "alpha_mask_scans": 0,
    }


def _add_stats(a: Dict[str, int], b: Dict[str, int]) -> Dict[str, int]:
    out = dict(a)
    for k, v in b.items():
        out[k] = out.get(k, 0) + int(v)
    return out


def stable_descending_order(values: np.ndarray) -> np.ndarray:
    values = np.asarray(values, dtype=np.float64).reshape(-1)
    index = np.arange(values.size, dtype=np.int64)
    return np.lexsort((index, -values)).astype(np.int64)


def mul_u52_limbs(a: int, b: int) -> Tuple[int, int, int]:
    a = int(a)
    b = int(b)
    assert 0 <= a < (1 << 52) and 0 <= b < (1 << 52)
    mask = (1 << 26) - 1
    a0, a1 = a & mask, a >> 26
    b0, b1 = b & mask, b >> 26
    p0 = a0 * b0
    l0 = p0 & mask
    carry = p0 >> 26
    p1 = a0 * b1 + a1 * b0 + carry
    l1 = p1 & mask
    carry = p1 >> 26
    l2 = a1 * b1 + carry
    return l0, l1, l2


def compare_unsigned_fractions(a: int, b: int, c: int, d: int) -> int:
    """Exact a/b vs c/d via 26-bit limbs. +1 / 0 / -1."""
    left = mul_u52_limbs(int(a), int(d))
    right = mul_u52_limbs(int(c), int(b))
    for limb in (2, 1, 0):
        if left[limb] > right[limb]:
            return 1
        if left[limb] < right[limb]:
            return -1
    return 0


def _log2_lut(frac_bits: int, lut_bits: int) -> np.ndarray:
    count = 1 << lut_bits
    return np.round(np.log2(1.0 + np.arange(count) / count) * (1 << frac_bits)).astype(np.int64)


def fixed_log2_q(x: int, frac_bits: int, lut_bits: int, lut: Optional[np.ndarray] = None) -> int:
    x = int(x)
    assert 0 < x < (1 << 52)
    if lut is None:
        lut = _log2_lut(frac_bits, lut_bits)
    exponent = x.bit_length() - 1
    if exponent >= lut_bits:
        top = x >> (exponent - lut_bits)
    else:
        top = x << (lut_bits - exponent)
    index = top & ((1 << lut_bits) - 1)
    return int(exponent) * (1 << frac_bits) + int(lut[index])


def log2_one_plus_fraction_q(
    numerator: int, denominator: int, frac_bits: int, lut_bits: int, lut: Optional[np.ndarray] = None
) -> int:
    return fixed_log2_q(int(numerator) + int(denominator), frac_bits, lut_bits, lut) - fixed_log2_q(
        int(denominator), frac_bits, lut_bits, lut
    )


@dataclass
class ImpScheduler:
    k: int = K_DEFAULT
    alpha: float = ALPHA_DEFAULT
    min_rel: float = MIN_REL_POWER
    swap_pass: int = SWAP_PASS
    score_frac: int = SCORE_FRAC
    log_lut_bits: int = LOG_LUT_BITS
    top_c: Optional[int] = None
    swap_m: Optional[int] = None
    stats: Dict[str, int] = field(default_factory=_empty_stats)

    def __post_init__(self) -> None:
        self.lut = _log2_lut(self.score_frac, self.log_lut_bits)
        self.rel_scale = 1 << 16
        self.rel_thr = int(round(self.min_rel * self.rel_scale))
        self.alpha_scale = 1 << 15
        self.alpha_sq = int(round(self.alpha * self.alpha * self.alpha_scale))

    def run(self, power_q: np.ndarray, noise_q: int) -> Tuple[np.ndarray, np.ndarray, int]:
        p = np.asarray(power_q, dtype=object)
        b, nc = p.shape
        k = self.k
        noise_q = int(noise_q)
        self.stats = _empty_stats()
        depth = nc if self.top_c is None else min(max(k, int(self.top_c)), nc)
        strongest = np.array([max(int(x) for x in p[u, :]) for u in range(b)], dtype=object)
        user_order = stable_descending_order(np.array([int(x) for x in strongest], dtype=np.float64))
        users = user_order[:k].copy()
        sorted_cols = np.zeros((b, nc), dtype=np.int64)
        eligible = np.zeros((b, nc), dtype=bool)
        for user in range(b):
            sorted_cols[user] = stable_descending_order(np.array([int(x) for x in p[user, :]], dtype=np.float64))
            peak = int(strongest[user])
            for c in range(nc):
                eligible[user, c] = int(p[user, c]) * self.rel_scale >= peak * self.rel_thr
        col_total = np.array([sum(int(p[u, c]) for u in users) for c in range(nc)], dtype=object)
        self.stats["colsum_addsub"] += k * nc
        codes, score, _frac = self._assign(p, users, col_total, sorted_cols, eligible, noise_q, depth)
        self.stats["assignments_evaluated"] += 1
        max_m = b - k if self.swap_m is None else int(self.swap_m)
        for _pass in range(max(0, int(self.swap_pass))):
            improved = False
            for position in range(k):
                alternatives = [u for u in range(b) if u not in set(users.tolist())]
                if self.swap_m is not None:
                    alt_peaks = np.array([int(strongest[u]) for u in alternatives], dtype=np.float64)
                    order = stable_descending_order(alt_peaks)
                    alternatives = [alternatives[i] for i in order[: min(max_m, len(alternatives))]]
                best_users = users.copy()
                best_codes = codes.copy()
                best_score = score
                best_col = col_total.copy()
                old_user = int(users[position])
                for cand in alternatives:
                    trial = users.copy()
                    trial[position] = cand
                    trial_total = np.array(
                        [int(col_total[c]) - int(p[old_user, c]) + int(p[cand, c]) for c in range(nc)],
                        dtype=object,
                    )
                    self.stats["colsum_addsub"] += 2 * nc
                    upper, bstats = self._upper_bound(p, trial, trial_total, sorted_cols, noise_q, depth)
                    self.stats = _add_stats(self.stats, bstats)
                    if upper <= best_score:
                        self.stats["assignment_bound_prunes"] += 1
                        continue
                    tc, ts, _ = self._assign(p, trial, trial_total, sorted_cols, eligible, noise_q, depth)
                    self.stats["assignments_evaluated"] += 1
                    if ts > best_score:
                        best_users, best_codes, best_score, best_col = trial, tc, ts, trial_total
                if best_score > score:
                    users, codes, score, col_total = best_users, best_codes, best_score, best_col
                    improved = True
            if not improved:
                break
        n_assign_ref = 1 + max(0, int(self.swap_pass)) * k * (b - k)
        self.stats["reference_assignments"] = n_assign_ref
        self.stats["reference_divisions"] = n_assign_ref * k * nc
        self.stats["divisions"] = 0
        return users.astype(np.int64), codes.astype(np.int64), int(score)

    def _assign(
        self,
        p: np.ndarray,
        users: np.ndarray,
        col_total: np.ndarray,
        sorted_cols: np.ndarray,
        eligible: np.ndarray,
        noise_q: int,
        depth: int,
    ) -> Tuple[np.ndarray, int, Tuple[np.ndarray, np.ndarray]]:
        k = len(users)
        nc = p.shape[1]
        codes = np.ones(k, dtype=np.int64)
        nums = np.ones(k, dtype=object)
        dens = np.ones(k, dtype=object)
        open_user = np.ones(k, dtype=bool)
        used = np.zeros(nc, dtype=bool)
        available = np.ones(nc, dtype=bool)
        elig_sub = eligible[users]
        for _ in range(k):
            found, row, col, n, d, st = self._stream(
                p, users, col_total, sorted_cols, open_user, available, elig_sub, noise_q, True, depth
            )
            self.stats = _add_stats(self.stats, st)
            if not found:
                available = ~used if (~used).any() else np.ones(nc, dtype=bool)
                found, row, col, n, d, st = self._stream(
                    p, users, col_total, sorted_cols, open_user, available, elig_sub, noise_q, True, depth
                )
                self.stats = _add_stats(self.stats, st)
                if not found:
                    found, row, col, n, d, st = self._stream(
                        p, users, col_total, sorted_cols, open_user, available, np.ones((k, nc), dtype=bool),
                        noise_q, False, depth,
                    )
                    self.stats = _add_stats(self.stats, st)
            if not found:
                raise RuntimeError("no feasible pair")
            codes[row] = col
            nums[row] = n
            dens[row] = d
            open_user[row] = False
            used[col] = True
            selected = p[int(users[row])]
            self.stats["alpha_mask_scans"] += nc
            if int(n) > 0:
                for c in range(nc):
                    if int(selected[c]) * self.alpha_scale >= int(n) * self.alpha_sq:
                        available[c] = False
            available[used] = False
            if open_user.any() and not available.any():
                available = ~used if (~used).any() else np.ones(nc, dtype=bool)
        score = 0
        for row in range(k):
            score += log2_one_plus_fraction_q(int(nums[row]), int(dens[row]), self.score_frac, self.log_lut_bits, self.lut)
            self.stats["log_lut_reads"] += 2
        return codes, int(score), (nums, dens)

    def _stream(
        self,
        p: np.ndarray,
        users: np.ndarray,
        col_total: np.ndarray,
        sorted_cols: np.ndarray,
        open_user: np.ndarray,
        available: np.ndarray,
        eligible: np.ndarray,
        noise_q: int,
        use_bound: bool,
        depth: int,
    ) -> Tuple[bool, int, int, int, int, Dict[str, int]]:
        k = len(users)
        nc = p.shape[1]
        st = _empty_stats()
        found = False
        best_row = best_col = 0
        best_n, best_d = 0, 1
        best_linear = 10**18
        open_rows = np.flatnonzero(open_user)
        if open_rows.size == 0:
            return False, 0, 0, 0, 1, st
        peaks = np.array([max(int(x) for x in p[int(users[r]), :]) for r in open_rows], dtype=np.float64)
        open_rows = open_rows[stable_descending_order(peaks)]
        for row in open_rows:
            user = int(users[int(row)])
            order = sorted_cols[user]
            for cursor in range(min(depth, nc)):
                column = int(order[cursor])
                numerator = int(p[user, column])
                st["candidates_visited"] += 1
                if use_bound and found:
                    cmp = compare_unsigned_fractions(numerator, noise_q, best_n, best_d)
                    st["ratio_comparisons"] += 1
                    if cmp < 0:
                        st["ratio_bound_stops"] += 1
                        break
                if (not available[column]) or (not eligible[int(row), column]):
                    continue
                denom = max(int(col_total[column]) - numerator + noise_q, 1)
                linear = int(row) + column * k
                if not found:
                    choose = True
                else:
                    cmp = compare_unsigned_fractions(numerator, denom, best_n, best_d)
                    st["ratio_comparisons"] += 1
                    choose = cmp > 0 or (cmp == 0 and linear < best_linear)
                if choose:
                    found = True
                    best_row, best_col, best_n, best_d, best_linear = int(row), column, numerator, denom, linear
        return found, best_row, best_col, best_n, best_d, st

    def _upper_bound(
        self,
        p: np.ndarray,
        users: np.ndarray,
        col_total: np.ndarray,
        sorted_cols: np.ndarray,
        noise_q: int,
        depth: int,
    ) -> Tuple[int, Dict[str, int]]:
        k = len(users)
        nc = p.shape[1]
        st = _empty_stats()
        upper = 0
        for row in range(k):
            user = int(users[row])
            order = sorted_cols[user]
            best_n, best_d = 0, 1
            found = False
            for cursor in range(min(depth, nc)):
                column = int(order[cursor])
                numerator = int(p[user, column])
                st["bound_candidates_visited"] += 1
                if found:
                    cmp = compare_unsigned_fractions(numerator, noise_q, best_n, best_d)
                    st["ratio_comparisons"] += 1
                    if cmp < 0:
                        st["ratio_bound_stops"] += 1
                        break
                denom = max(int(col_total[column]) - numerator + noise_q, 1)
                if not found:
                    choose = True
                else:
                    cmp = compare_unsigned_fractions(numerator, denom, best_n, best_d)
                    st["ratio_comparisons"] += 1
                    choose = cmp > 0
                if choose:
                    found = True
                    best_n, best_d = numerator, denom
            upper += log2_one_plus_fraction_q(best_n, best_d, self.score_frac, self.log_lut_bits, self.lut)
            st["log_lut_reads"] += 2
        return int(upper), st


def divider_ref_ops(b: int = 16, k: int = 8, nc: int = 128, swap_pass: int = 1) -> Dict[str, int]:
    n_assign = 1 + max(0, swap_pass) * k * (b - k)
    return {
        "assignments": n_assign,
        "restoring_divs": n_assign * k * nc,
        "div_cycles_serial": n_assign * k * nc * 64,
    }


def stage1_ops(b: int = 16, nt: int = 128, nc: int = 128) -> Dict[str, int]:
    cmac = b * nt * nc
    return {
        "complex_mac": cmac,
        "current_fpga_real_8x4_mul": cmac * 4,
        "new_ternary_addsub": cmac * 4,
        "gain_mul": b * nc * 2,
        "power_square": b * nc * 2,
        "current_fpga_s1_mac_cycles": 16 * 16,
        "current_fpga_s1_unload_cycles": b * nc,
    }
