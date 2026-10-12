"""Unit checks for IMP cross-product and log2 ROM vs MATLAB."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from imp_s2 import compare_unsigned_fractions, fixed_log2_q, log2_one_plus_fraction_q, _log2_lut


def test_frac():
    assert compare_unsigned_fractions(3, 2, 4, 3) == 1  # 1.5 > 1.333
    assert compare_unsigned_fractions(1, 3, 1, 2) == -1
    assert compare_unsigned_fractions(2, 4, 1, 2) == 0
    # 16-bit DSP path
    assert compare_unsigned_fractions(4000, 7, 3900, 7) == 1


def test_log2():
    lut = _log2_lut(8, 6)
    for x in (1, 2, 3, 7, 16, 100, 255, 1024, 65535):
        hw = fixed_log2_q(x, 8, 6, lut)
        ref = int(round(np.log2(x) * 256))
        assert abs(hw - ref) <= 4, (x, hw, ref)
    s = log2_one_plus_fraction_q(3, 2, 8, 6, lut)
    ref = int(round(np.log2(1 + 3 / 2) * 256))
    assert abs(s - ref) <= 2, (s, ref)


if __name__ == "__main__":
    test_frac()
    test_log2()
    print("unit ok")
    lut = _log2_lut(8, 6)
    print("lut", ",".join(str(int(x)) for x in lut))
