"""Validated HE-100 endpoint-pair readout for beamforming stage 2.

This module never programs weights. The caller must ensure the requested
endpoint-pair codebook is resident at the supplied addresses.
"""
import numpy as np


def endpoint_pair_mvm(array, x, addr, *, it_time=8, seg_h=8,
                      repeats=2, batch_size=128, antipodal=True):
    """Return positive-column minus negative-column accumulated output."""
    row0, col0, rows, cols = map(int, addr)
    value = np.asarray(x)
    if value.ndim == 1:
        value = value[None, :]
    if value.ndim != 2 or value.shape[1] != rows:
        raise ValueError("x must have shape [samples, addr_rows]")
    if value.shape[0] == 0:
        return np.zeros((0, cols // 2), dtype=np.float64)
    if not np.issubdtype(value.dtype, np.integer):
        raise TypeError("x must contain integers")
    if value.min() < -127 or value.max() > 127:
        raise ValueError("antipodal mode requires input in [-127,127]")
    if cols % 2:
        raise ValueError("endpoint-pair layout requires an even column count")
    if it_time < 1 or seg_h < 1 or repeats < 1 or batch_size < 1:
        raise ValueError("timing, segmentation, repeats, and batch size must be positive")
    q = np.ascontiguousarray(value, dtype=np.int8)
    if not np.any(q):
        return np.zeros((len(q), cols // 2), dtype=np.float64)
    outputs = []
    for _repeat in range(repeats):
        accumulated = np.zeros((len(q), cols // 2), dtype=np.float64)
        for start in range(0, rows, seg_h):
            height = min(seg_h, rows - start)
            for b0 in range(0, len(q), batch_size):
                b1 = min(b0 + batch_size, len(q))
                part = q[b0:b1, start:start + height]
                yp = np.asarray(array.calculate(
                    part, addr=[row0 + start, col0, height, cols],
                    it_time=it_time, data_type=7, expand_mode=1, ret_mode=0), dtype=np.float64)
                dp = yp[:, 0::2] - yp[:, 1::2]
                if antipodal:
                    yn = np.asarray(array.calculate(
                        -part, addr=[row0 + start, col0, height, cols],
                        it_time=it_time, data_type=7, expand_mode=1, ret_mode=0), dtype=np.float64)
                    dn = yn[:, 0::2] - yn[:, 1::2]
                    accumulated[b0:b1] += (dp - dn) / 2.0
                else:
                    accumulated[b0:b1] += dp
        outputs.append(accumulated)
    return np.mean(outputs, axis=0)


def complex_hf_resident64(array, hr, hi, *, calibration=None,
                          it_time=8, seg_h=8, repeats=2, batch_size=128,
                          addr_fr=(0, 0, 128, 128),
                          addr_fi=(128, 0, 128, 128)):
    """Compute complex H@F for 64 resident endpoint-pair codewords."""
    kwargs = dict(it_time=it_time, seg_h=seg_h, repeats=repeats,
                  batch_size=batch_size, antipodal=True)
    hr_fr = endpoint_pair_mvm(array, hr, addr_fr, **kwargs)
    hi_fi = endpoint_pair_mvm(array, hi, addr_fi, **kwargs)
    hr_fi = endpoint_pair_mvm(array, hr, addr_fi, **kwargs)
    hi_fr = endpoint_pair_mvm(array, hi, addr_fr, **kwargs)
    real = hr_fr - hi_fi
    imag = hr_fi + hi_fr
    if calibration is not None:
        real = calibration["real"]["slope"] * real + calibration["real"]["intercept"]
        imag = calibration["imag"]["slope"] * imag + calibration["imag"]["intercept"]
    return real + 1j * imag
