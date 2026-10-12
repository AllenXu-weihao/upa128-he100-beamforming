#!/usr/bin/python
"""16x8 UPA companion to UPA128.m with an optional HE-100 path.

The digital path is a direct Python port of UPA128.m:

1. jointly fit the 2-D complex ternary codebook;
2. generate the deterministic 16-user UPA channel and quantize it to int8;
3. execute the fixed-point H@F query and SLNR assignment;
4. synthesize the deterministic QPSK antenna samples.

The hardware path keeps the same communication model and inserts the
validated HE-100 endpoint-differential operations:

1. store the 128-codeword real/imaginary planes in Fr0/Fi0/Fr1/Fi1;
2. measure H@F on RRAM and repeat the CPU SLNR assignment;
3. store the selected 128x8 precoder in Wr0/Wi0/Wr1/Wi1;
4. identify the effective F@s precoder with full-rank Hadamard pilots;
5. evaluate Sum-rate under one common total-power constraint.

Running without --execute never instantiates SDKArray or changes hardware.

MATLAB source: UPA128.m
MATLAB SHA256: d2d22da9c931788983d36720a1f66d47e4442c1418dbf66930cd78e213316d09
Board runtime: /usr/bin/python 3.8.15 / NumPy 1.23.4
Version label: 20260915 / 915
"""

import argparse
import csv
import hashlib
import json
import math
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np


VERSION = "UPA128_HE100_20260915"
MATLAB_SOURCE_NAME = "UPA128.m"
MATLAB_SOURCE_SHA256 = (
    "d2d22da9c931788983d36720a1f66d47e4442c1418dbf66930cd78e213316d09"
)
AUDIT_VERSION = "endpoint_differential_mvm_v1_20260915"
DECODE_UNCERTAIN = 99

SCRIPT_DIR = Path(__file__).resolve().parent
BOARD_ROOT = Path("/root/He-100_Demo/Simple_MVM/boshushuxing")
for candidate in (SCRIPT_DIR, BOARD_ROOT, BOARD_ROOT.parent.parent):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

try:
    from He100_sdk.sdk_array_newsystem import SDKArray  # type: ignore
except ImportError:
    SDKArray = None


QUERY_ADDR = {
    "Fr0": [0, 0, 128, 128],
    "Fi0": [128, 0, 128, 128],
    "Fr1": [256, 0, 128, 128],
    "Fi1": [384, 0, 128, 128],
}

PRECODER_ADDR = {
    "Wr0": [512, 0, 8, 128],
    "Wi0": [520, 0, 8, 128],
    "Wr1": [528, 0, 8, 128],
    "Wi1": [536, 0, 8, 128],
}


def save_array(folder, name, value, csv_output=True):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    value = np.asarray(value)
    np.save(folder / (name + ".npy"), value)
    if not csv_output or value.ndim > 2:
        return
    if np.iscomplexobj(value):
        np.savetxt(folder / (name + "_real.csv"), value.real,
                   delimiter=",", fmt="%.12g")
        np.savetxt(folder / (name + "_imag.csv"), value.imag,
                   delimiter=",", fmt="%.12g")
    else:
        fmt = "%d" if np.issubdtype(value.dtype, np.integer) else "%.12g"
        np.savetxt(folder / (name + ".csv"), value,
                   delimiter=",", fmt=fmt)


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False),
                    encoding="utf-8")


def write_rows(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError("rows must not be empty")
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def mround(value):
    """MATLAB round: ties go away from zero."""
    value = np.asarray(value)
    return np.sign(value) * np.floor(np.abs(value) + 0.5)


def normalized_columns(value):
    value = np.asarray(value)
    denom = np.maximum(np.linalg.norm(value, axis=0, keepdims=True),
                       np.finfo(float).eps)
    return value / denom


def normalized_total_power(value, streams=8):
    value = np.asarray(value)
    denom = max(float(np.linalg.norm(value, "fro")), np.finfo(float).eps)
    return value * (math.sqrt(float(streams)) / denom)


def complex_metrics(reference, estimate):
    reference = np.asarray(reference)
    estimate = np.asarray(estimate)
    denom = max(float(np.mean(np.abs(reference) ** 2)), 1e-15)
    ref0 = reference.ravel() - reference.mean()
    est0 = estimate.ravel() - estimate.mean()
    corr_denom = max(float(np.linalg.norm(ref0) * np.linalg.norm(est0)),
                     1e-15)
    return {
        "complex_nrmse": float(np.sqrt(
            np.mean(np.abs(estimate - reference) ** 2) / denom)),
        "complex_correlation": float(abs(np.vdot(ref0, est0)) / corr_denom),
        "max_absolute_error": float(np.max(np.abs(estimate - reference))),
    }


def build_upa_geometry(nh=16, nv=8):
    nt = nh * nv
    h_index = np.arange(nh, dtype=float) - (nh - 1) / 2.0
    v_index = np.arange(nv, dtype=float) - (nv - 1) / 2.0
    # MATLAB ndgrid(...); (:): the first dimension varies fastest.
    ih = np.tile(h_index, nv)
    iv = np.repeat(v_index, nh)
    array_pos_lambda = np.column_stack(
        (np.zeros(nt), 0.5 * ih, 0.5 * iv))

    uh = -1.0 + 2.0 * np.arange(nh) / nh
    uv = -1.0 + 2.0 * np.arange(nv) / nv
    dh = np.exp(-1j * np.pi * h_index[:, None] * uh[None, :])
    dv = np.exp(-1j * np.pi * v_index[:, None] * uv[None, :])
    dft2d = np.kron(dv, dh)
    uh_grid = np.tile(uh, nv)
    uv_grid = np.repeat(uv, nh)
    direct = np.exp(-1j * np.pi * (
        ih[:, None] * uh_grid[None, :] +
        iv[:, None] * uv_grid[None, :]))
    order_error = float(np.linalg.norm(dft2d - direct, "fro") /
                        np.linalg.norm(direct, "fro"))
    if order_error >= 1e-12:
        raise RuntimeError("horizontal-fast Kronecker ordering failed")
    visible_codes = np.flatnonzero(
        uh_grid ** 2 + uv_grid ** 2 < 1.0 - 1e-12)
    return {
        "nh": nh,
        "nv": nv,
        "nt": nt,
        "h_index": h_index,
        "v_index": v_index,
        "ih": ih,
        "iv": iv,
        "array_pos_lambda": array_pos_lambda,
        "u_h": uh,
        "u_v": uv,
        "u_h_grid": uh_grid,
        "u_v_grid": uv_grid,
        "dft2d": dft2d,
        "visible_codes": visible_codes,
        "ordering_error": order_error,
    }


def project_sparse_alphabet(value, alphabet, lam, rho):
    output = np.zeros(value.shape, dtype=np.complex128)
    best_cost = np.full(value.shape, np.inf)
    for item in alphabet:
        cost = 0.5 * rho * np.abs(value - item) ** 2 + lam * (item != 0)
        take = cost < best_cost
        best_cost[take] = cost[take]
        output[take] = item
    return output


def gram_loss(value, target_gram):
    error = value.conj().T @ value - target_gram
    return float(np.sum(np.abs(error) ** 2).real)


def fit_proposed_1bit_codebook(observation, dft2d, cfg):
    """Direct port of UPA128.m::fit_proposed_1bit_codebook."""
    alphabet = np.asarray(
        [0, 1, -1, 1j, -1j, 1 + 1j, 1 - 1j, -1 + 1j, -1 - 1j],
        dtype=np.complex128)
    n = dft2d.shape[0]
    if observation.shape[0] != n:
        raise ValueError("observation and DFT row dimensions differ")
    target_field = observation.conj().T @ dft2d
    target_gram = dft2d.conj().T @ dft2d
    target_gram = (target_gram + target_gram.conj().T) / 2.0
    aa = observation @ observation.conj().T
    aa = (aa + aa.conj().T) / 2.0
    af = observation @ target_field
    w = dft2d.copy()
    z = project_sparse_alphabet(
        w, alphabet, cfg["lambda"], cfg["rho"])
    objective = []
    curvature = []
    mu = float(cfg["mu0"])
    relative_change = float("inf")
    identity = np.eye(n)
    for iteration in range(1, int(cfg["max_iter"]) + 1):
        old = w
        gram_error = w.conj().T @ w - target_gram
        gradient = 4.0 * w @ gram_error
        old_loss = gram_loss(w, target_gram)
        mu_trial = mu
        while True:
            lhs = aa + (cfg["rho"] / 2.0 +
                        cfg["gamma"] * mu_trial / 2.0) * identity
            rhs = (af + cfg["rho"] / 2.0 * z +
                   cfg["gamma"] * mu_trial / 2.0 * w -
                   2.0 * cfg["gamma"] * w @ gram_error)
            candidate = np.linalg.solve(lhs, rhs)
            delta = candidate - w
            majorizer = (old_loss + float(np.vdot(gradient, delta).real) +
                          0.5 * mu_trial *
                          float(np.linalg.norm(delta, "fro") ** 2))
            if gram_loss(candidate, target_gram) <= majorizer + 1e-12:
                break
            mu_trial *= cfg["backtrack"]
        w = candidate
        mu = mu_trial
        z = project_sparse_alphabet(
            w, alphabet, cfg["lambda"], cfg["rho"])
        field_error = observation.conj().T @ w - target_field
        value = (float(np.linalg.norm(field_error, "fro") ** 2) +
                 cfg["gamma"] * gram_loss(w, target_gram) +
                 0.5 * cfg["rho"] *
                 float(np.linalg.norm(w - z, "fro") ** 2) +
                 cfg["lambda"] * int(np.count_nonzero(z)))
        objective.append(value)
        curvature.append(mu)
        relative_change = float(
            np.linalg.norm(w - old, "fro") /
            max(1.0, float(np.linalg.norm(old, "fro"))))
        print("CODEBOOK_FIT iteration=%d objective=%.6e change=%.3e" %
              (iteration, value, relative_change), flush=True)
        if relative_change < cfg["tol"]:
            break
    info = {
        "objective": objective,
        "curvature": curvature,
        "iterations": len(objective),
        "relative_field_error": float(
            np.linalg.norm(observation.conj().T @ z - target_field, "fro") /
            max(float(np.linalg.norm(target_field, "fro")),
                np.finfo(float).eps)),
        "relative_gram_error": float(
            np.linalg.norm(z.conj().T @ z - target_gram, "fro") /
            max(float(np.linalg.norm(target_gram, "fro")),
                np.finfo(float).eps)),
        "nonzero_fraction": float(np.count_nonzero(z) / z.size),
        "final_relative_change": relative_change,
    }
    return z, info


def codebook_observation(geometry, cfg):
    axis = np.linspace(-0.98, 0.98, int(cfg["observation_axis"]))
    # MATLAB ndgrid/(:) order.
    obs_h = np.tile(axis, len(axis))
    obs_v = np.repeat(axis, len(axis))
    visible = obs_h ** 2 + obs_v ** 2 < 1.0
    obs_h = obs_h[visible]
    obs_v = obs_v[visible]
    element_field = np.sqrt(np.maximum(
        1.0 - obs_h ** 2 - obs_v ** 2, 0.0)) ** cfg["element_exponent"]
    observation = np.exp(-1j * np.pi * (
        geometry["ih"][:, None] * obs_h[None, :] +
        geometry["iv"][:, None] * obs_v[None, :])) / math.sqrt(
            geometry["nt"])
    return observation * element_field[None, :]


def get_codebook(geometry, cache_path, refit=False):
    cfg = {
        "nh": 16,
        "nv": 8,
        "observation_axis": 41,
        "gamma": 0.1,
        "rho": 20.0,
        "lambda": 1.0,
        "max_iter": 30,
        "tol": 1e-6,
        "mu0": 1.0,
        "backtrack": 2.0,
        "element_exponent": 1.0,
        "algorithm_version": 1,
        "python_port_version": VERSION,
    }
    cfg_json = json.dumps(cfg, sort_keys=True)
    cache_path = Path(cache_path)
    if cache_path.is_file() and not refit:
        with np.load(cache_path, allow_pickle=False) as cached:
            saved_cfg = str(cached["config_json"].item())
            codebook = cached["codebook"]
            if saved_cfg == cfg_json and codebook.shape == (128, 128):
                info = json.loads(str(cached["fit_info_json"].item()))
                print("Loaded verified UPA codebook cache: %s" % cache_path,
                      flush=True)
                return codebook, info, cfg, True
    observation = codebook_observation(geometry, cfg)
    print("Joint 2-D ADCB fit: %d antennas, %d codewords, %d observations" %
          (geometry["nt"], geometry["nt"], observation.shape[1]),
          flush=True)
    codebook, info = fit_proposed_1bit_codebook(
        observation, geometry["dft2d"], cfg)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        cache_path,
        codebook=codebook,
        config_json=np.asarray(cfg_json),
        fit_info_json=np.asarray(json.dumps(info, sort_keys=True)))
    return codebook, info, cfg, False


def umi_pathloss_deterministic(d2d, d3d, fc, h_bs, h_ut, is_los):
    c0 = 3e8
    fc_ghz = fc / 1e9
    d2d = max(float(d2d), 10.0)
    d3d = max(float(d3d), 10.0)
    break_point = (4.0 * max(h_bs - 1.0, 0.1) *
                   max(h_ut - 1.0, 0.1) * fc / c0)
    los1 = 32.4 + 21.0 * math.log10(d3d) + 20.0 * math.log10(fc_ghz)
    los2 = (32.4 + 40.0 * math.log10(d3d) +
            20.0 * math.log10(fc_ghz) -
            9.5 * math.log10(break_point ** 2 + (h_bs - h_ut) ** 2))
    los_loss = los1 if d2d <= break_point else los2
    if is_los:
        return los_loss
    nlos = (35.3 * math.log10(d3d) + 22.4 +
            21.3 * math.log10(fc_ghz) - 0.3 * (h_ut - 1.5))
    return max(los_loss, nlos)


def upa_channel_row(array_pos, azimuth, elevation, element_exponent):
    azimuth = math.radians(float(azimuth))
    elevation = math.radians(float(elevation))
    direction = np.asarray([
        math.cos(elevation) * math.cos(azimuth),
        math.cos(elevation) * math.sin(azimuth),
        math.sin(elevation),
    ])
    row = np.exp(1j * 2.0 * np.pi * (array_pos @ direction))
    row = row / math.sqrt(array_pos.shape[0])
    if element_exponent > 0:
        row = row * max(direction[0], 0.0) ** element_exponent
    return row


def deterministic_special_upa_channel(positions, bs_position, array_pos,
                                      fc, element_exponent, los_mask):
    c0 = 3e8
    positions = np.asarray(positions, dtype=float)
    bs_position = np.asarray(bs_position, dtype=float)
    relative = positions - bs_position[None, :]
    distance_2d = np.hypot(relative[:, 0], relative[:, 1])
    distance_3d = np.sqrt(np.sum(relative ** 2, axis=1))
    azimuth = np.degrees(np.arctan2(relative[:, 1], relative[:, 0]))
    elevation = np.degrees(np.arctan2(relative[:, 2], distance_2d))
    los_mask = np.asarray(los_mask, dtype=bool)
    if len(los_mask) != len(positions) or not np.all(
            positions[:, 2] < bs_position[2]):
        raise ValueError("invalid deterministic user/LOS configuration")
    channel = np.zeros((len(positions), len(array_pos)), dtype=np.complex128)
    path_loss_db = np.zeros(len(positions))
    path_az_el = []
    path_power = []
    path_delay = []
    base_az_offset = np.asarray([0.0, 6.0, -11.0, 17.0])
    base_el_offset = np.asarray([0.0, 2.5, -3.5, 5.0])
    for user0 in range(len(positions)):
        user = user0 + 1  # MATLAB's deterministic formulas are one-based.
        path_loss_db[user0] = umi_pathloss_deterministic(
            distance_2d[user0], distance_3d[user0], fc, bs_position[2],
            max(positions[user0, 2], 1.5), bool(los_mask[user0]))
        beta = 10.0 ** (-path_loss_db[user0] / 10.0)
        if los_mask[user0]:
            powers = np.asarray([0.74, 0.14, 0.08, 0.04])
            angular_scale = 0.72
        else:
            powers = np.asarray([0.48, 0.27, 0.16, 0.09])
            angular_scale = 1.15
        direction_sign = 1 - 2 * (user % 2)
        az_path = azimuth[user0] + direction_sign * angular_scale * base_az_offset
        el_path = (elevation[user0] + angular_scale * base_el_offset *
                   np.asarray([1, direction_sign, 1, direction_sign]))
        delays = np.asarray([
            0.0, 45.0 + 0.7 * user, 125.0 + 1.1 * user,
            260.0 + 1.7 * user]) * 1e-9
        row = np.zeros(array_pos.shape[0], dtype=np.complex128)
        for path in range(4):
            steering = upa_channel_row(
                array_pos, az_path[path], el_path[path], element_exponent)
            deterministic_phase = 2.0 * np.pi * (
                (0.173 * user + 0.271 * (path + 1) +
                 0.037 * user * (path + 1)) % 1.0)
            propagation_phase = -2.0 * np.pi * fc * (
                distance_3d[user0] / c0 + delays[path])
            coefficient = (math.sqrt(beta * len(array_pos) * powers[path]) *
                           np.exp(1j *
                                  (propagation_phase + deterministic_phase)))
            row += coefficient * steering
        channel[user0] = row
        path_az_el.append(np.column_stack((az_path, el_path)).tolist())
        path_power.append(powers.tolist())
        path_delay.append(delays.tolist())
    info = {
        "positions_m": positions.tolist(),
        "base_station_m": bs_position.tolist(),
        "distance_2d_m": distance_2d.tolist(),
        "distance_3d_m": distance_3d.tolist(),
        "azimuth_deg": azimuth.tolist(),
        "elevation_deg": elevation.tolist(),
        "is_los": los_mask.tolist(),
        "path_loss_db": path_loss_db.tolist(),
        "path_azimuth_elevation_deg": path_az_el,
        "path_power": path_power,
        "path_delay_sec": path_delay,
        "deterministic": True,
    }
    return channel, info


def quantize_channel_q8(channel):
    peak = float(np.max(np.abs(np.concatenate(
        (channel.real.ravel(), channel.imag.ravel())))))
    scale = max(peak / 127.0, np.finfo(float).tiny)
    real = np.clip(mround(channel.real / scale), -127, 127).astype(np.int8)
    imag = np.clip(mround(channel.imag / scale), -127, 127).astype(np.int8)
    return real, imag, scale


def ternary_complex_mac(hr, hi, wr, wi):
    hr64 = np.asarray(hr, dtype=np.int64)
    hi64 = np.asarray(hi, dtype=np.int64)
    wr64 = np.asarray(wr, dtype=np.int64)
    wi64 = np.asarray(wi, dtype=np.int64)
    real = hr64 @ wr64 - hi64 @ wi64
    imag = hr64 @ wi64 + hi64 @ wr64
    return real.astype(np.int32), imag.astype(np.int32)


def normalized_power_fixed(mac_real, mac_imag, gain_q15, drop_bits=16):
    gain = np.asarray(gain_q15, dtype=np.int64)[None, :]
    response_real = np.asarray(mac_real, dtype=np.int64) * gain
    response_imag = np.asarray(mac_imag, dtype=np.int64) * gain
    ar = np.abs(response_real).astype(np.uint64)
    ai = np.abs(response_imag).astype(np.uint64)
    rounding = np.uint64(2 ** (drop_bits - 1))
    power = ((ar * ar + ai * ai + rounding) >>
             np.uint64(drop_bits)).astype(np.uint64)
    return power, response_real, response_imag


def fixed_slnr_metric(power_q, noise_q, metric_bits=32,
                      metric_frac_bits=12):
    power_q = np.asarray(power_q, dtype=np.uint64)
    rows, cols = power_q.shape
    output = np.zeros((rows, cols), dtype=np.uint32)
    column_total = power_q.sum(axis=0, dtype=np.uint64)
    fraction_scale = 2 ** metric_frac_bits
    maximum = 2 ** metric_bits - 1
    noise_q = int(noise_q)
    for row in range(rows):
        for col in range(cols):
            signal = int(power_q[row, col])
            leakage = int(column_total[col]) - signal
            denominator = max(leakage + noise_q, 1)
            output[row, col] = min(
                (signal * fraction_scale) // denominator, maximum)
    return output


def assign_fixed_codes(power_q, users, alpha, noise_q, metric_bits,
                       metric_frac_bits, min_relative_power):
    selected_power = np.asarray(power_q, dtype=np.uint64)[users]
    k, nc = selected_power.shape
    metric = fixed_slnr_metric(
        selected_power, noise_q, metric_bits, metric_frac_bits)
    relative_scale = 2 ** 16
    relative_threshold = int(mround(
        min_relative_power * relative_scale).item())
    eligible = np.zeros((k, nc), dtype=bool)
    for row in range(k):
        row_peak = int(selected_power[row].max())
        eligible[row] = (
            selected_power[row].astype(object) * relative_scale >=
            row_peak * relative_threshold)
    codes = np.zeros(k, dtype=np.int64)
    selected_metric = np.zeros(k, dtype=np.uint32)
    open_user = np.ones(k, dtype=bool)
    used_code = np.zeros(nc, dtype=bool)
    available = np.ones(nc, dtype=bool)
    alpha_scale = 2 ** 15
    alpha_squared = int(mround(alpha ** 2 * alpha_scale).item())
    for _assignment in range(k):
        masked = metric.astype(float)
        masked[~open_user, :] = -np.inf
        masked[:, ~available] = -np.inf
        masked[~eligible] = -np.inf
        flat = np.argmax(masked.ravel(order="F"))
        row, col = np.unravel_index(flat, masked.shape, order="F")
        if not np.isfinite(masked[row, col]):
            available = ~used_code
            if not np.any(available):
                available[:] = True
            masked = metric.astype(float)
            masked[~open_user, :] = -np.inf
            masked[:, ~available] = -np.inf
            masked[~eligible] = -np.inf
            flat = np.argmax(masked.ravel(order="F"))
            row, col = np.unravel_index(flat, masked.shape, order="F")
            if not np.isfinite(masked[row, col]):
                masked = metric.astype(float)
                masked[~open_user, :] = -np.inf
                masked[:, ~available] = -np.inf
                flat = np.argmax(masked.ravel(order="F"))
                row, col = np.unravel_index(flat, masked.shape, order="F")
        codes[row] = col
        selected_metric[row] = metric[row, col]
        open_user[row] = False
        used_code[col] = True
        selected_value = int(selected_power[row, col])
        if selected_value > 0:
            available = np.asarray([
                int(item) * alpha_scale < selected_value * alpha_squared
                for item in selected_power[row]], dtype=bool)
        available[used_code] = False
        if not np.any(available) and np.any(open_user):
            available = ~used_code
            if not np.any(available):
                available[:] = True
    total_score = float(np.sum(np.log2(
        1.0 + selected_metric.astype(float) / 2 ** metric_frac_bits)))
    return codes, total_score, selected_metric


def fixed_slnr_swap_select(power_q, k, alpha, noise_q, max_pass,
                           metric_bits, metric_frac_bits,
                           min_relative_power):
    power_q = np.asarray(power_q, dtype=np.uint64)
    b, nc = power_q.shape
    if k > b or k > nc:
        raise ValueError("K exceeds user or codeword count")
    strongest = power_q.max(axis=1)
    users = np.argsort(-strongest.astype(np.float64), kind="stable")[:k]
    codes, total_score, chosen_metric = assign_fixed_codes(
        power_q, users, alpha, noise_q, metric_bits, metric_frac_bits,
        min_relative_power)
    for _pass in range(max(0, int(mround(max_pass).item()))):
        improved = False
        for position in range(k):
            alternatives = [item for item in range(b) if item not in users]
            best_users = users.copy()
            best_codes = codes.copy()
            best_score = total_score
            best_metric = chosen_metric.copy()
            for candidate in alternatives:
                trial = users.copy()
                trial[position] = candidate
                trial_codes, trial_score, trial_metric = assign_fixed_codes(
                    power_q, trial, alpha, noise_q, metric_bits,
                    metric_frac_bits, min_relative_power)
                if trial_score > best_score + 1e-12:
                    best_users = trial
                    best_codes = trial_codes
                    best_score = trial_score
                    best_metric = trial_metric
            if best_score > total_score + 1e-12:
                users = best_users
                codes = best_codes
                total_score = best_score
                chosen_metric = best_metric
                improved = True
        if not improved:
            break
    return users, codes, total_score, chosen_metric


def deterministic_qpsk(k, n_symbols):
    map_real = np.asarray([1, -1, -1, 1], dtype=np.int8)
    map_imag = np.asarray([1, 1, -1, -1], dtype=np.int8)
    payload_real = np.zeros((k, n_symbols), dtype=np.int8)
    payload_imag = np.zeros((k, n_symbols), dtype=np.int8)
    symbol = np.arange(n_symbols)
    for stream0 in range(k):
        stream = stream0 + 1
        phase_index = ((2 * stream - 1) * symbol +
                       stream * (stream - 1) // 2) % 4
        payload_real[stream0] = map_real[phase_index]
        payload_imag[stream0] = map_imag[phase_index]
    return payload_real, payload_imag


def ternary_payload_synthesis(wr, wi, payload_real, payload_imag, gain_q15):
    wr = np.asarray(wr, dtype=np.int64)
    wi = np.asarray(wi, dtype=np.int64)
    gain = np.asarray(gain_q15, dtype=np.int64)[:, None]
    drive_real = np.asarray(payload_real, dtype=np.int64) * gain
    drive_imag = np.asarray(payload_imag, dtype=np.int64) * gain
    real = wr @ drive_real - wi @ drive_imag
    imag = wr @ drive_imag + wi @ drive_real
    return real.astype(np.int32), imag.astype(np.int32)


def rate_details(h_selected, precoder, noise_w, p_stream_w):
    effective = np.asarray(h_selected) @ np.asarray(precoder)
    power = np.abs(effective) ** 2
    signal = np.diag(power)
    interference = power.sum(axis=1) - signal
    sinr = p_stream_w * signal / (
        p_stream_w * interference + noise_w)
    stream_rate = np.log2(1.0 + sinr)
    return {
        "sum_rate_bps_per_hz": float(stream_rate.sum()),
        "beamformer_frobenius_power": float(
            np.linalg.norm(precoder, "fro") ** 2),
        "effective_channel": effective,
        "power": power,
        "signal": signal,
        "interference": interference,
        "sinr": sinr,
        "stream_rate": stream_rate,
    }


def save_rate(folder, label, details, users, codes):
    save_array(folder, label + "_effective_channel",
               details["effective_channel"], True)
    save_array(folder, label + "_power", details["power"], True)
    rows = []
    for index in range(len(users)):
        rows.append({
            "stream": index + 1,
            "user_zero_based": int(users[index]),
            "user_one_based": int(users[index]) + 1,
            "code_zero_based": int(codes[index]),
            "code_one_based": int(codes[index]) + 1,
            "signal_power": float(details["signal"][index]),
            "interference_power": float(details["interference"][index]),
            "sinr": float(details["sinr"][index]),
            "rate_bps_per_hz": float(details["stream_rate"][index]),
        })
    write_rows(Path(folder) / (label + "_per_stream.csv"), rows)
    summary = {
        "sum_rate_bps_per_hz": details["sum_rate_bps_per_hz"],
        "beamformer_frobenius_power":
            details["beamformer_frobenius_power"],
        "users_zero_based": [int(item) for item in users],
        "codes_zero_based": [int(item) for item in codes],
    }
    write_json(Path(folder) / (label + ".json"), summary)
    return summary


def endpoint_encode(q):
    q = np.asarray(q, dtype=np.int8)
    if not np.all(np.isin(q, (-1, 0, 1))):
        raise ValueError("endpoint source must be ternary")
    output = np.full((q.shape[0], q.shape[1] * 2), -8, dtype=np.int8)
    output[:, 0::2][q > 0] = 7
    output[:, 1::2][q < 0] = 7
    return output


def decode_endpoint_difference(difference, positive_threshold=10,
                               zero_threshold=5):
    if positive_threshold <= zero_threshold:
        raise ValueError("positive threshold must exceed zero threshold")
    difference = np.asarray(difference, dtype=np.int16)
    output = np.full(difference.shape, DECODE_UNCERTAIN, dtype=np.int8)
    output[difference > positive_threshold] = 1
    output[difference < -positive_threshold] = -1
    output[np.abs(difference) < zero_threshold] = 0
    return output


def weight_audit(actual, target, positive_threshold=10, zero_threshold=5,
                 grade_a_tolerance=1, grade_b_tolerance=2):
    actual = np.asarray(actual, dtype=np.int16)
    target = np.asarray(target, dtype=np.int16)
    if actual.shape != target.shape or actual.ndim != 2 or actual.shape[1] % 2:
        raise ValueError("actual/target must be equal endpoint matrices")
    actual_diff = actual[:, 0::2] - actual[:, 1::2]
    target_diff = target[:, 0::2] - target[:, 1::2]
    if np.any(target_diff % 15 != 0):
        raise ValueError("target endpoint differences must be -15/0/+15")
    target_q = (target_diff // 15).astype(np.int8)
    decoded = decode_endpoint_difference(
        actual_diff, positive_threshold, zero_threshold)
    uncertain = decoded == DECODE_UNCERTAIN
    correct = decoded == target_q
    clear_wrong = ~(uncertain | correct)
    continuous = actual_diff.astype(float) / 15.0
    error = continuous - target_q.astype(float)
    denom = max(float(np.mean(target_q.astype(float) ** 2)), 1e-15)
    metrics = {
        "audit_version": AUDIT_VERSION,
        "decode_rule": {
            "positive": "d > +%d" % positive_threshold,
            "zero": "abs(d) < %d" % zero_threshold,
            "negative": "d < -%d" % positive_threshold,
            "boundaries": "equal-to-threshold values are uncertain",
        },
        "logical_correct_rate": float(np.mean(correct)),
        "uncertain_rate": float(np.mean(uncertain)),
        "clear_wrong_rate": float(np.mean(clear_wrong)),
        "logical_fail_rate": float(np.mean(~correct)),
        "continuous_weight_mae": float(np.mean(np.abs(error))),
        "continuous_weight_nrmse": float(np.sqrt(
            np.mean(error ** 2) / denom)),
        "grade_a_rate": float(np.mean(
            np.abs(actual_diff - target_diff) <= grade_a_tolerance)),
        "grade_b_rate": float(np.mean(
            np.abs(actual_diff - target_diff) <= grade_b_tolerance)),
        "exact_cell_error_rate": float(np.mean(actual != target)),
        "exact_pair_error_rate_diagnostic": float(np.mean(
            actual_diff != target_diff)),
    }
    return metrics, actual_diff, target_q, decoded, continuous


def weight_audit_pass(metrics, args):
    return bool(
        metrics["logical_fail_rate"] <= args.max_logical_fail_rate and
        metrics["clear_wrong_rate"] <= args.max_clear_wrong_rate and
        metrics["continuous_weight_nrmse"] <= args.max_weight_nrmse and
        metrics["grade_b_rate"] >= args.min_grade_b_rate)


def endpoint_pair_mvm(array, x, addr, *, it_time=8, seg_h=8,
                      repeats=2, batch_size=128, antipodal=True):
    """HE-100 MVM followed by physical column-pair subtraction."""
    row0, col0, rows, cols = map(int, addr)
    value = np.asarray(x)
    if value.ndim == 1:
        value = value[None, :]
    if value.ndim != 2 or value.shape[1] != rows:
        raise ValueError("x must have shape [samples, addr_rows]")
    if not np.issubdtype(value.dtype, np.integer):
        raise TypeError("x must contain integers")
    if value.size and (value.min() < -127 or value.max() > 127):
        raise ValueError("antipodal input must stay in [-127,127]")
    if cols % 2:
        raise ValueError("endpoint layout requires an even column count")
    if min(it_time, seg_h, repeats, batch_size) < 1:
        raise ValueError("hardware timing/count values must be positive")
    q = np.ascontiguousarray(value, dtype=np.int8)
    if len(q) == 0 or not np.any(q):
        return np.zeros((len(q), cols // 2), dtype=float)
    outputs = []
    for _repeat in range(repeats):
        accumulated = np.zeros((len(q), cols // 2), dtype=float)
        for start in range(0, rows, seg_h):
            height = min(seg_h, rows - start)
            for batch0 in range(0, len(q), batch_size):
                batch1 = min(batch0 + batch_size, len(q))
                part = q[batch0:batch1, start:start + height]
                yp = np.asarray(array.calculate(
                    part, addr=[row0 + start, col0, height, cols],
                    it_time=it_time, data_type=7, expand_mode=1,
                    ret_mode=0), dtype=float)
                dp = yp[:, 0::2] - yp[:, 1::2]
                if antipodal:
                    yn = np.asarray(array.calculate(
                        -part, addr=[row0 + start, col0, height, cols],
                        it_time=it_time, data_type=7, expand_mode=1,
                        ret_mode=0), dtype=float)
                    dn = yn[:, 0::2] - yn[:, 1::2]
                    accumulated[batch0:batch1] += (dp - dn) / 2.0
                else:
                    accumulated[batch0:batch1] += dp
        outputs.append(accumulated)
    return np.mean(outputs, axis=0)


def program_and_verify(array, key, target, addr, out_dir, args):
    key_dir = Path(out_dir) / key
    key_dir.mkdir(parents=True, exist_ok=True)
    save_array(key_dir, "target_endpoint", target, True)
    before = np.asarray(array.get_weight_int4(addr=addr, verbose=0),
                        dtype=np.int8)
    save_array(key_dir, "before_program", before, True)
    attempts = []
    final_actual = None
    for attempt in range(1, args.max_program_attempts + 1):
        attempt_dir = key_dir / ("attempt_%02d" % attempt)
        attempt_dir.mkdir(parents=True, exist_ok=True)
        mapping = array.set_weight_int4(
            weight=np.asarray(target, dtype=np.int8), addr=addr,
            prog_cycle=args.prog_cycle, verbose=0, return_log=1)
        reads = []
        for read_index in range(1, args.weight_readbacks + 1):
            actual = np.asarray(
                array.get_weight_int4(addr=addr, verbose=0), dtype=np.int8)
            reads.append(actual)
            save_array(attempt_dir, "read_%02d" % read_index, actual, True)
        final_actual = np.rint(np.median(
            np.stack(reads), axis=0)).astype(np.int8)
        audit, diff, target_q, decoded, continuous = weight_audit(
            final_actual, target,
            positive_threshold=args.positive_threshold,
            zero_threshold=args.zero_threshold,
            grade_a_tolerance=args.grade_a_tolerance,
            grade_b_tolerance=args.grade_b_tolerance)
        passed = weight_audit_pass(audit, args)
        save_array(attempt_dir, "median_endpoint", final_actual, True)
        save_array(attempt_dir, "pair_difference", diff, True)
        save_array(attempt_dir, "target_ternary", target_q, True)
        save_array(attempt_dir, "decoded_ternary_99_uncertain", decoded, True)
        save_array(attempt_dir, "continuous_weight", continuous, True)
        item = {
            "attempt": attempt,
            "mapping_success_pct_reported_by_sdk": (
                None if mapping is None else float(mapping)),
            "audit": audit,
            "pass": passed,
        }
        write_json(attempt_dir / "metrics.json", item)
        attempts.append(item)
        print(("PROGRAM_VERIFY key=%s attempt=%d logical_fail=%.6f "
               "weight_nrmse=%.6f grade_b=%.6f pass=%s") %
              (key, attempt, audit["logical_fail_rate"],
               audit["continuous_weight_nrmse"], audit["grade_b_rate"],
               passed), flush=True)
        if passed:
            break
    final_audit, diff, target_q, decoded, continuous = weight_audit(
        final_actual, target,
        positive_threshold=args.positive_threshold,
        zero_threshold=args.zero_threshold,
        grade_a_tolerance=args.grade_a_tolerance,
        grade_b_tolerance=args.grade_b_tolerance)
    passed = weight_audit_pass(final_audit, args)
    save_array(key_dir, "final_actual_endpoint", final_actual, True)
    save_array(key_dir, "final_pair_difference", diff, True)
    save_array(key_dir, "final_target_ternary", target_q, True)
    save_array(key_dir, "final_decoded_ternary_99_uncertain", decoded, True)
    save_array(key_dir, "final_continuous_weight", continuous, True)
    result = {
        "key": key,
        "addr": list(addr),
        "attempts": attempts,
        "final_audit": final_audit,
        "pass": passed,
    }
    write_json(key_dir / "final_result.json", result)
    return result


def fit_columns(raw, ideal):
    raw = np.asarray(raw, dtype=float)
    ideal = np.asarray(ideal, dtype=float)
    raw_mean = raw.mean(axis=0)
    ideal_mean = ideal.mean(axis=0)
    centered = raw - raw_mean
    denominator = np.sum(centered ** 2, axis=0)
    numerator = np.sum(centered * (ideal - ideal_mean), axis=0)
    slope = np.zeros(raw.shape[1], dtype=float)
    valid = denominator > 1e-12
    slope[valid] = numerator[valid] / denominator[valid]
    intercept = ideal_mean - slope * raw_mean
    return slope, intercept


def apply_fit(raw, fit):
    return np.asarray(raw, dtype=float) * fit["slope"] + fit["intercept"]


def calibration_inputs(rows, n_train, n_valid, amplitudes, rng):
    amplitudes = np.asarray(amplitudes, dtype=np.int16)
    train_sign = rng.choice(
        np.asarray([-1, 0, 1], dtype=np.int16),
        size=(n_train, rows), p=[0.4, 0.2, 0.4])
    valid_sign = rng.choice(
        np.asarray([-1, 0, 1], dtype=np.int16),
        size=(n_valid, rows), p=[0.4, 0.2, 0.4])
    train_amp = rng.choice(amplitudes, size=(n_train, 1))
    valid_amp = rng.choice(amplitudes, size=(n_valid, 1))
    train = (train_sign * train_amp).astype(np.int8)
    valid = (valid_sign * valid_amp).astype(np.int8)
    return train, valid


def calibrate_tiles(array, q_tiles, addresses, out_dir, args, rng,
                    prefix):
    rows = next(iter(q_tiles.values())).shape[0]
    train_x, valid_x = calibration_inputs(
        rows, args.calibration_train_samples,
        args.calibration_validation_samples,
        args.calibration_amplitudes, rng)
    save_array(out_dir, prefix + "_train_input", train_x, True)
    save_array(out_dir, prefix + "_validation_input", valid_x, True)
    fits = {}
    reports = {}
    for key, q in q_tiles.items():
        ideal_train = train_x.astype(np.int64) @ q.astype(np.int64)
        ideal_valid = valid_x.astype(np.int64) @ q.astype(np.int64)
        raw_train = endpoint_pair_mvm(
            array, train_x, addresses[key], it_time=args.it_time,
            seg_h=min(args.seg_h, rows), repeats=args.read_repeats,
            batch_size=args.batch_size, antipodal=True)
        raw_valid = endpoint_pair_mvm(
            array, valid_x, addresses[key], it_time=args.it_time,
            seg_h=min(args.seg_h, rows), repeats=args.read_repeats,
            batch_size=args.batch_size, antipodal=True)
        slope, intercept = fit_columns(raw_train, ideal_train)
        fit = {"slope": slope, "intercept": intercept}
        estimate = apply_fit(raw_valid, fit)
        metrics = complex_metrics(ideal_valid.astype(float), estimate)
        metrics.update({
            "slope_min": float(slope.min()),
            "slope_max": float(slope.max()),
            "slope_median": float(np.median(slope)),
            "intercept_min": float(intercept.min()),
            "intercept_max": float(intercept.max()),
            "validation_samples": int(len(valid_x)),
        })
        fits[key] = fit
        reports[key] = metrics
        tile_dir = Path(out_dir) / key
        save_array(tile_dir, "train_ideal", ideal_train, True)
        save_array(tile_dir, "train_raw", raw_train, True)
        save_array(tile_dir, "validation_ideal", ideal_valid, True)
        save_array(tile_dir, "validation_raw", raw_valid, True)
        save_array(tile_dir, "validation_estimate", estimate, True)
        save_array(tile_dir, "slope", slope, True)
        save_array(tile_dir, "intercept", intercept, True)
        print("CALIBRATION key=%s valid_nrmse=%.6f" %
              (key, metrics["complex_nrmse"]), flush=True)
    write_json(Path(out_dir) / (prefix + "_calibration_report.json"), reports)
    return fits, reports


def measure_query_half(array, hr, hi, fr_key, fi_key, fits, args):
    kwargs = {
        "it_time": args.it_time,
        "seg_h": args.seg_h,
        "repeats": args.read_repeats,
        "batch_size": args.batch_size,
        "antipodal": True,
    }
    hr_fr = apply_fit(endpoint_pair_mvm(
        array, hr, QUERY_ADDR[fr_key], **kwargs), fits[fr_key])
    hi_fi = apply_fit(endpoint_pair_mvm(
        array, hi, QUERY_ADDR[fi_key], **kwargs), fits[fi_key])
    hr_fi = apply_fit(endpoint_pair_mvm(
        array, hr, QUERY_ADDR[fi_key], **kwargs), fits[fi_key])
    hi_fr = apply_fit(endpoint_pair_mvm(
        array, hi, QUERY_ADDR[fr_key], **kwargs), fits[fr_key])
    return (hr_fr - hi_fi) + 1j * (hr_fi + hi_fr)


def measure_full_query(array, hr, hi, fits, out_dir, args):
    trials = []
    for trial in range(1, args.query_trials + 1):
        first = measure_query_half(
            array, hr, hi, "Fr0", "Fi0", fits, args)
        second = measure_query_half(
            array, hr, hi, "Fr1", "Fi1", fits, args)
        value = np.concatenate((first, second), axis=1)
        trials.append(value)
        save_array(out_dir, "query_trial_%02d" % trial, value, True)
    stack = np.stack(trials)
    estimate = (np.median(stack.real, axis=0) +
                1j * np.median(stack.imag, axis=0))
    save_array(out_dir, "query_median", estimate, True)
    return estimate


def hadamard(order):
    matrix = np.ones((1, 1), dtype=np.int8)
    while matrix.shape[0] < order:
        matrix = np.block([[matrix, matrix], [matrix, -matrix]])
    if matrix.shape != (order, order):
        raise ValueError("order must be a power of two")
    return matrix


def measure_rram_precoding(array, symbols, amplitudes, fits, out_dir, args):
    symbols = np.asarray(symbols)
    amplitudes = np.asarray(amplitudes, dtype=np.int16)
    scaled = amplitudes[:, None] * symbols
    input_real = mround(scaled.real).astype(np.int8)
    input_imag = mround(scaled.imag).astype(np.int8)
    if input_real.min() < -127 or input_real.max() > 127:
        raise ValueError("real precoder input exceeds signed int8 safety range")
    if input_imag.min() < -127 or input_imag.max() > 127:
        raise ValueError("imag precoder input exceeds signed int8 safety range")
    save_array(out_dir, "symbols_base", symbols, True)
    save_array(out_dir, "input_real_int8", input_real, True)
    save_array(out_dir, "input_imag_int8", input_imag, True)
    halves = []
    ranges = {}
    kwargs = {
        "it_time": args.it_time,
        "seg_h": min(args.seg_h, 8),
        "repeats": args.read_repeats,
        "batch_size": args.batch_size,
        "antipodal": True,
    }
    for half in (0, 1):
        wr_key = "Wr%d" % half
        wi_key = "Wi%d" % half
        wr_sr = endpoint_pair_mvm(
            array, input_real.T, PRECODER_ADDR[wr_key], **kwargs)
        wi_si = endpoint_pair_mvm(
            array, input_imag.T, PRECODER_ADDR[wi_key], **kwargs)
        wi_sr = endpoint_pair_mvm(
            array, input_real.T, PRECODER_ADDR[wi_key], **kwargs)
        wr_si = endpoint_pair_mvm(
            array, input_imag.T, PRECODER_ADDR[wr_key], **kwargs)
        for name, value in (
                ("wr_sr_%d" % half, wr_sr),
                ("wi_si_%d" % half, wi_si),
                ("wi_sr_%d" % half, wi_sr),
                ("wr_si_%d" % half, wr_si)):
            save_array(out_dir, name + "_raw", value, True)
            ranges[name] = {
                "min": float(value.min()),
                "max": float(value.max()),
                "max_abs": float(np.max(np.abs(value))),
            }
        real = apply_fit(wr_sr, fits[wr_key]) - apply_fit(
            wi_si, fits[wi_key])
        imag = apply_fit(wi_sr, fits[wi_key]) + apply_fit(
            wr_si, fits[wr_key])
        halves.append(real + 1j * imag)
    output = np.concatenate(halves, axis=1).T
    save_array(out_dir, "rram_antenna_output", output, True)
    write_json(Path(out_dir) / "raw_ranges.json", ranges)
    return output


def estimate_effective_precoder(output, base_pilot):
    gram = base_pilot @ base_pilot.conj().T
    if np.linalg.matrix_rank(gram) != base_pilot.shape[0]:
        raise ValueError("pilot is not full row rank")
    return output @ base_pilot.conj().T @ np.linalg.inv(gram)


def default_user_positions():
    return np.asarray([
        [35, -42, 0.0], [50, 20, 0.0], [65, -55, 0.0],
        [78, 5, 0.0], [92, 90, 0.0], [110, -120, 0.0],
        [125, -20, 0.0], [140, 55, 0.0], [158, -105, 0.0],
        [172, 10, 0.0], [192, 150, 0.0], [215, -145, 0.0],
        [58, -5, 4.0], [98, 35, 7.0], [150, -50, 11.0],
        [205, 95, 15.0],
    ], dtype=float)


def build_digital_model(args, dirs):
    nh, nv, nt, nc, b, k = 16, 8, 128, 128, 16, 8
    fc = 3.5e9
    bandwidth = 20e6
    noise_figure_db = 9.0
    p_tx_w = 1.0
    p_stream_w = p_tx_w / k
    noise_dbm = -174.0 + 10.0 * math.log10(bandwidth) + noise_figure_db
    noise_w = 10.0 ** ((noise_dbm - 30.0) / 10.0)
    geometry = build_upa_geometry(nh, nv)
    codebook, fit_info, fit_cfg, cache_used = get_codebook(
        geometry, args.codebook_cache, args.refit_codebook)
    allowed = np.asarray([-1.0, 0.0, 1.0])
    if not np.all(np.isin(codebook.real, allowed)):
        raise RuntimeError("real codebook is not ternary")
    if not np.all(np.isin(codebook.imag, allowed)):
        raise RuntimeError("imaginary codebook is not ternary")
    codebook_real = codebook.real.astype(np.int8)
    codebook_imag = codebook.imag.astype(np.int8)
    code_energy = np.sum(codebook_real.astype(float) ** 2 +
                         codebook_imag.astype(float) ** 2, axis=0)
    if np.any(code_energy <= 0):
        raise RuntimeError("zero codeword produced")
    gain_q15 = mround(
        (1.0 / np.sqrt(code_energy)) * 2 ** 15).astype(np.uint16)

    positions = default_user_positions()
    bs_position = np.asarray([0.0, 0.0, 20.0])
    los_mask = np.asarray(
        [0, 1, 1, 1, 0, 1, 0, 1, 1, 0, 1, 1, 1, 0, 1, 1],
        dtype=bool)
    channel, channel_info = deterministic_special_upa_channel(
        positions, bs_position, geometry["array_pos_lambda"], fc, 1.0,
        los_mask)
    hr, hi, channel_scale = quantize_channel_q8(channel)
    reconstructed = channel_scale * (
        hr.astype(float) + 1j * hi.astype(float))
    channel_nrmse = float(
        np.linalg.norm(reconstructed - channel, "fro") /
        max(float(np.linalg.norm(channel, "fro")), np.finfo(float).eps))

    mac_real, mac_imag = ternary_complex_mac(
        hr, hi, codebook_real, codebook_imag)
    raw_mac_bound = 2 * 127 * nt
    raw_mac_bits = 1 + math.ceil(math.log2(raw_mac_bound + 1))
    if raw_mac_bits != 16:
        raise RuntimeError("unexpected raw MAC bound")
    if (np.max(np.abs(mac_real.astype(np.int64))) > raw_mac_bound or
            np.max(np.abs(mac_imag.astype(np.int64))) > raw_mac_bound):
        raise RuntimeError("raw MAC exceeded proven bound")
    power, response_real, response_imag = normalized_power_fixed(
        mac_real, mac_imag, gain_q15, 16)
    noise_power_q = max(1, int(mround(
        (noise_w / p_stream_w) /
        max(channel_scale ** 2, np.finfo(float).tiny) *
        2 ** (2 * 15 - 16)).item()))
    visible = geometry["visible_codes"]
    users, local_codes, score, selected_metric = fixed_slnr_swap_select(
        power[:, visible], k, 0.95, noise_power_q, 1, 32, 12, 0.25)
    codes = visible[local_codes]
    final_metric = fixed_slnr_metric(
        power[np.ix_(users, visible)], noise_power_q, 32, 12)
    saturation_count = int(np.count_nonzero(final_metric == np.uint32(
        2 ** 32 - 1)))
    if saturation_count:
        raise RuntimeError("Q20.12 SLNR saturated")

    payload_real, payload_imag = deterministic_qpsk(k, 128)
    antenna_real, antenna_imag = ternary_payload_synthesis(
        codebook_real[:, codes], codebook_imag[:, codes],
        payload_real, payload_imag, gain_q15[codes])
    antenna_float = (antenna_real.astype(float) +
                     1j * antenna_imag.astype(float)) / 2 ** 15
    precoder_raw = (codebook_real[:, codes].astype(float) +
                    1j * codebook_imag[:, codes].astype(float))
    precoder = normalized_columns(precoder_raw)
    digital_rate = rate_details(
        channel[users], precoder, noise_w, p_stream_w)

    save_array(dirs["01_codebook"], "codebook_ternary", codebook, True)
    save_array(dirs["01_codebook"], "code_energy", code_energy, True)
    save_array(dirs["01_codebook"], "column_gain_q15", gain_q15, True)
    save_array(dirs["01_codebook"], "visible_codes_zero_based", visible, True)
    write_json(dirs["01_codebook"] / "fit_info.json", {
        "cache_used": cache_used,
        "cache_path": str(args.codebook_cache),
        "fit_configuration": fit_cfg,
        "fit_information": fit_info,
        "horizontal_fast_ordering_error": geometry["ordering_error"],
    })
    save_array(dirs["02_channel"], "channel_float", channel, True)
    save_array(dirs["02_channel"], "channel_q8_real", hr, True)
    save_array(dirs["02_channel"], "channel_q8_imag", hi, True)
    write_json(dirs["02_channel"] / "channel_info.json", channel_info)
    write_json(dirs["02_channel"] / "quantization.json", {
        "shared_scale": channel_scale,
        "nrmse": channel_nrmse,
        "bits": 8,
        "range": [-127, 127],
    })
    save_array(dirs["03_digital"], "mac_real", mac_real, True)
    save_array(dirs["03_digital"], "mac_imag", mac_imag, True)
    save_array(dirs["03_digital"], "normalized_response_real_q15",
               response_real, True)
    save_array(dirs["03_digital"], "normalized_response_imag_q15",
               response_imag, True)
    save_array(dirs["03_digital"], "beam_power_q14", power, True)
    save_array(dirs["03_digital"], "payload_real", payload_real, True)
    save_array(dirs["03_digital"], "payload_imag", payload_imag, True)
    save_array(dirs["03_digital"], "antenna_real_q15", antenna_real, True)
    save_array(dirs["03_digital"], "antenna_imag_q15", antenna_imag, True)
    save_array(dirs["03_digital"], "antenna_float", antenna_float, True)
    save_array(dirs["03_digital"], "selected_precoder", precoder, True)
    save_rate(dirs["08_rate"], "digital_matlab_equivalent",
              digital_rate, users, codes)
    selection_rows = []
    for stream in range(k):
        code = int(codes[stream])
        user = int(users[stream])
        selection_rows.append({
            "stream": stream + 1,
            "user_zero_based": user,
            "user_one_based": user + 1,
            "code_zero_based": code,
            "code_one_based": code + 1,
            "user_x_m": positions[user, 0],
            "user_y_m": positions[user, 1],
            "user_z_m": positions[user, 2],
            "horizontal_direction_cosine": geometry["u_h_grid"][code],
            "vertical_direction_cosine": geometry["u_v_grid"][code],
            "beam_power_q14": int(power[user, code]),
            "slnr_q20_12": int(selected_metric[stream]),
        })
    write_rows(dirs["03_digital"] / "selection.csv", selection_rows)
    digital_summary = {
        "version": VERSION,
        "matlab_source_sha256": MATLAB_SOURCE_SHA256,
        "configuration": {
            "horizontal": nh,
            "vertical": nv,
            "antennas": nt,
            "codewords": nc,
            "visible_codewords": int(len(visible)),
            "candidate_users": b,
            "selected_streams": k,
            "carrier_hz": fc,
            "bandwidth_hz": bandwidth,
            "noise_w": noise_w,
            "p_stream_w": p_stream_w,
        },
        "channel_scale": channel_scale,
        "channel_quantization_nrmse": channel_nrmse,
        "raw_mac_bits": raw_mac_bits,
        "noise_power_q14": noise_power_q,
        "slnr_score": score,
        "slnr_saturation_count": saturation_count,
        "selected_users_zero_based": users.tolist(),
        "selected_users_one_based": (users + 1).tolist(),
        "selected_codes_zero_based": codes.tolist(),
        "selected_codes_one_based": (codes + 1).tolist(),
        "sum_rate_bps_per_hz": digital_rate["sum_rate_bps_per_hz"],
        "qpsk_symbol_matrix_rank": int(np.linalg.matrix_rank(
            payload_real.astype(float) + 1j * payload_imag.astype(float))),
    }
    write_json(dirs["03_digital"] / "digital_summary.json",
               digital_summary)
    return {
        "geometry": geometry,
        "codebook_real": codebook_real,
        "codebook_imag": codebook_imag,
        "code_energy": code_energy,
        "gain_q15": gain_q15,
        "channel": channel,
        "channel_real_q8": hr,
        "channel_imag_q8": hi,
        "channel_scale": channel_scale,
        "noise_w": noise_w,
        "p_stream_w": p_stream_w,
        "digital_mac_real": mac_real,
        "digital_mac_imag": mac_imag,
        "digital_power": power,
        "digital_users": users,
        "digital_codes": codes,
        "digital_rate": digital_rate,
        "payload": payload_real.astype(float) +
            1j * payload_imag.astype(float),
        "digital_summary": digital_summary,
    }


def hardware_experiment(model, dirs, args):
    if SDKArray is None:
        raise RuntimeError("HE-100 SDK is unavailable; --execute is board-only")
    array = SDKArray(args.chip_id, adc_cal_en=0)
    fr = model["codebook_real"]
    fi = model["codebook_imag"]

    query_q = {
        "Fr0": fr[:, :64],
        "Fi0": fi[:, :64],
        "Fr1": fr[:, 64:],
        "Fi1": fi[:, 64:],
    }
    query_endpoint = {
        key: endpoint_encode(value) for key, value in query_q.items()}
    query_program = {}
    for key in ("Fr0", "Fi0", "Fr1", "Fi1"):
        query_program[key] = program_and_verify(
            array, key, query_endpoint[key], QUERY_ADDR[key],
            dirs["04_query_program"], args)
    if not all(item["pass"] for item in query_program.values()):
        raise RuntimeError("query codebook failed MVM-grade weight audit")
    write_json(dirs["04_query_program"] / "program_summary.json",
               query_program)

    rng = np.random.default_rng(args.seed)
    query_fits, query_calibration = calibrate_tiles(
        array, query_q, QUERY_ADDR, dirs["05_query_mvm"] / "calibration",
        args, rng, "query")
    query = measure_full_query(
        array, model["channel_real_q8"], model["channel_imag_q8"],
        query_fits, dirs["05_query_mvm"] / "measurements", args)
    digital_query = (model["digital_mac_real"].astype(float) +
                     1j * model["digital_mac_imag"].astype(float))
    query_metrics = complex_metrics(digital_query, query)
    query_int_real = mround(query.real).astype(np.int32)
    query_int_imag = mround(query.imag).astype(np.int32)
    hardware_power, _, _ = normalized_power_fixed(
        query_int_real, query_int_imag, model["gain_q15"], 16)
    visible = model["geometry"]["visible_codes"]
    noise_power_q = model["digital_summary"]["noise_power_q14"]
    users, local_codes, score, metric = fixed_slnr_swap_select(
        hardware_power[:, visible], 8, 0.95, noise_power_q,
        1, 32, 12, 0.25)
    codes = visible[local_codes]
    save_array(dirs["05_query_mvm"], "rram_query_complex", query, True)
    save_array(dirs["05_query_mvm"], "rram_query_rounded_real",
               query_int_real, True)
    save_array(dirs["05_query_mvm"], "rram_query_rounded_imag",
               query_int_imag, True)
    save_array(dirs["05_query_mvm"], "rram_beam_power_q14",
               hardware_power, True)
    write_json(dirs["05_query_mvm"] / "query_metrics.json", {
        "matrix_metrics_vs_digital": query_metrics,
        "calibration": query_calibration,
        "slnr_score": score,
        "selected_users_zero_based": users.tolist(),
        "selected_codes_zero_based": codes.tolist(),
        "selected_metric_q20_12": metric.tolist(),
        "user_overlap_with_digital": int(len(set(users.tolist()) & set(
            model["digital_users"].tolist()))),
        "pair_overlap_with_digital": int(len(set(zip(users.tolist(),
            codes.tolist())) & set(zip(model["digital_users"].tolist(),
                                      model["digital_codes"].tolist())))),
    })

    w_raw = (fr[:, codes].astype(float) +
             1j * fi[:, codes].astype(float))
    norms = np.linalg.norm(w_raw, axis=0)
    precoder_q = {
        "Wr0": fr[:64, codes].T,
        "Wi0": fi[:64, codes].T,
        "Wr1": fr[64:, codes].T,
        "Wi1": fi[64:, codes].T,
    }
    precoder_endpoint = {
        key: endpoint_encode(value) for key, value in precoder_q.items()}
    precoder_program = {}
    for key in ("Wr0", "Wi0", "Wr1", "Wi1"):
        precoder_program[key] = program_and_verify(
            array, key, precoder_endpoint[key], PRECODER_ADDR[key],
            dirs["06_precoder_program"], args)
    if not all(item["pass"] for item in precoder_program.values()):
        raise RuntimeError("selected precoder failed MVM-grade weight audit")
    write_json(dirs["06_precoder_program"] / "program_summary.json",
               precoder_program)

    precoder_fits, precoder_calibration = calibrate_tiles(
        array, precoder_q, PRECODER_ADDR,
        dirs["07_precoding"] / "calibration", args, rng, "precoder")
    base_h = hadamard(8).astype(float)
    pilot = np.tile((1.0 + 1.0j) * base_h,
                    args.pilot_block_repeats)
    if np.linalg.matrix_rank(pilot) != 8:
        raise RuntimeError("Hadamard identification pilot lost rank")
    payload = model["payload"]
    if np.linalg.matrix_rank(payload) == 8:
        raise RuntimeError("expected MATLAB QPSK payload to be rank deficient")

    all_trials = []
    for nominal_amplitude in args.precoding_amplitudes:
        stream_amplitudes = np.maximum(
            1, mround(nominal_amplitude * norms.min() / norms)).astype(np.int8)
        target_with_gain = w_raw * stream_amplitudes[None, :]
        target_power = normalized_total_power(target_with_gain, 8)
        matched_rate = rate_details(
            model["channel"][users], target_power,
            model["noise_w"], model["p_stream_w"])
        save_rate(dirs["08_rate"],
                  "amp_%02d_matched_cpu" % nominal_amplitude,
                  matched_rate, users, codes)
        for trial in range(1, args.precoding_trials + 1):
            trial_dir = (dirs["07_precoding"] /
                         ("amp_%02d_trial_%02d" %
                          (nominal_amplitude, trial)))
            output = measure_rram_precoding(
                array, pilot, stream_amplitudes, precoder_fits,
                trial_dir / "identification_pilot", args)
            effective = estimate_effective_precoder(output, pilot)
            effective_power = normalized_total_power(effective, 8)
            metrics = complex_metrics(target_power, effective_power)
            measured_rate = rate_details(
                model["channel"][users], effective_power,
                model["noise_w"], model["p_stream_w"])
            save_array(trial_dir, "target_total_power", target_power, True)
            save_array(trial_dir, "effective_precoder", effective, True)
            save_array(trial_dir, "effective_total_power",
                       effective_power, True)
            if trial == 1:
                payload_output = measure_rram_precoding(
                    array, payload, stream_amplitudes, precoder_fits,
                    trial_dir / "matlab_qpsk_payload", args)
                payload_target = target_with_gain @ payload
                payload_metrics = complex_metrics(payload_target,
                                                  payload_output)
            else:
                payload_metrics = None
            rate_summary = save_rate(
                dirs["08_rate"] /
                ("amp_%02d_trial_%02d" % (nominal_amplitude, trial)),
                "rram_measured", measured_rate, users, codes)
            item = {
                "nominal_amplitude": nominal_amplitude,
                "trial": trial,
                "stream_input_amplitudes": stream_amplitudes.tolist(),
                "matched_cpu_sum_rate_bps_per_hz":
                    matched_rate["sum_rate_bps_per_hz"],
                "rram_sum_rate_bps_per_hz":
                    measured_rate["sum_rate_bps_per_hz"],
                "beamformer_metrics_after_total_power": metrics,
                "direct_matlab_qpsk_payload_metrics": payload_metrics,
                "rram_beamformer_frobenius_power":
                    rate_summary["beamformer_frobenius_power"],
            }
            write_json(trial_dir / "trial_result.json", item)
            all_trials.append(item)
            print("PRECODING_RESULT amp=%d trial=%d rate=%.12f nrmse=%.6f" %
                  (nominal_amplitude, trial,
                   measured_rate["sum_rate_bps_per_hz"],
                   metrics["complex_nrmse"]), flush=True)

    amplitude_summary = []
    for amplitude in args.precoding_amplitudes:
        rows = [item for item in all_trials
                if item["nominal_amplitude"] == amplitude]
        rates = np.asarray([item["rram_sum_rate_bps_per_hz"]
                            for item in rows])
        nrmse = np.asarray([
            item["beamformer_metrics_after_total_power"]["complex_nrmse"]
            for item in rows])
        amplitude_summary.append({
            "nominal_amplitude": amplitude,
            "stream_input_amplitudes": rows[0]["stream_input_amplitudes"],
            "matched_cpu_sum_rate_bps_per_hz":
                rows[0]["matched_cpu_sum_rate_bps_per_hz"],
            "rram_rate_mean_bps_per_hz": float(rates.mean()),
            "rram_rate_std_bps_per_hz": float(rates.std()),
            "rram_rate_min_bps_per_hz": float(rates.min()),
            "rram_rate_max_bps_per_hz": float(rates.max()),
            "beamformer_nrmse_mean": float(nrmse.mean()),
            "beamformer_nrmse_std": float(nrmse.std()),
        })
    recommended = min(amplitude_summary,
                      key=lambda item: item["beamformer_nrmse_mean"])
    ideal_precoder = normalized_columns(w_raw)
    selected_ideal_rate = rate_details(
        model["channel"][users], ideal_precoder,
        model["noise_w"], model["p_stream_w"])
    save_rate(dirs["08_rate"], "rram_selection_cpu_ideal",
              selected_ideal_rate, users, codes)
    final = {
        "status": "complete",
        "completed_at": datetime.now().isoformat(),
        "run_label": args.run_label,
        "version": VERSION,
        "digital_reference": model["digital_summary"],
        "rram_query": {
            "selected_users_zero_based": users.tolist(),
            "selected_codes_zero_based": codes.tolist(),
            "matrix_metrics_vs_digital": query_metrics,
            "slnr_score": score,
        },
        "query_weight_program": query_program,
        "query_calibration": query_calibration,
        "precoder_weight_program": precoder_program,
        "precoder_calibration": precoder_calibration,
        "rram_selection_cpu_ideal_sum_rate_bps_per_hz":
            selected_ideal_rate["sum_rate_bps_per_hz"],
        "amplitudes": amplitude_summary,
        "recommended_amplitude_by_minimum_nrmse": recommended,
        "qpsk_payload_rank": int(np.linalg.matrix_rank(payload)),
        "identification_pilot_rank": int(np.linalg.matrix_rank(pilot)),
        "interpretation": (
            "Sum-rate uses F_eff identified by a full-rank Hadamard pilot; "
            "the MATLAB QPSK sequence is measured as payload but is not used "
            "to invert all eight precoder columns because its row rank is below 8."
        ),
    }
    write_json(Path(dirs["00_conditions"]).parent / "summary.json", final)
    return final


def validate_args(parser, args):
    if not args.run_label or any(
            char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
            for char in args.run_label):
        parser.error("run-label must contain only letters, digits, '_' or '-'")
    if args.positive_threshold <= args.zero_threshold:
        parser.error("positive-threshold must exceed zero-threshold")
    if args.grade_b_tolerance < args.grade_a_tolerance:
        parser.error("grade-b-tolerance must be >= grade-a-tolerance")
    if min(args.calibration_amplitudes) < 1 or max(
            args.calibration_amplitudes) > 127:
        parser.error("calibration amplitudes must stay in 1..127")
    if min(args.precoding_amplitudes) < 1 or max(
            args.precoding_amplitudes) > 63:
        parser.error("precoding amplitudes must stay in 1..63")


def parse_integer_list(value):
    return [int(item.strip()) for item in value.split(",") if item.strip()]


def main():
    parser = argparse.ArgumentParser(
        description="UPA128.m companion with optional HE-100 execution")
    parser.add_argument("--execute", action="store_true",
                        help="program and measure HE-100; default is digital only")
    parser.add_argument("--run-label", default="20260915")
    parser.add_argument("--output-root", type=Path,
                        default=SCRIPT_DIR / "UPA128_HE100_results")
    parser.add_argument("--codebook-cache", type=Path,
                        default=SCRIPT_DIR / "UPA128_ADCB_cache_20260915.npz")
    parser.add_argument("--refit-codebook", action="store_true")
    parser.add_argument("--chip-id", type=int, default=1)
    parser.add_argument("--prog-cycle", type=int, default=480)
    parser.add_argument("--max-program-attempts", type=int, default=3)
    parser.add_argument("--weight-readbacks", type=int, default=3)
    parser.add_argument("--positive-threshold", type=int, default=10)
    parser.add_argument("--zero-threshold", type=int, default=5)
    parser.add_argument("--grade-a-tolerance", type=int, default=1)
    parser.add_argument("--grade-b-tolerance", type=int, default=2)
    parser.add_argument("--max-logical-fail-rate", type=float, default=0.01)
    parser.add_argument("--max-clear-wrong-rate", type=float, default=0.001)
    parser.add_argument("--max-weight-nrmse", type=float, default=0.03)
    parser.add_argument("--min-grade-b-rate", type=float, default=0.99)
    parser.add_argument("--it-time", type=int, default=8)
    parser.add_argument("--seg-h", type=int, default=8)
    parser.add_argument("--read-repeats", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--query-trials", type=int, default=3)
    parser.add_argument("--calibration-train-samples", type=int, default=160)
    parser.add_argument("--calibration-validation-samples", type=int,
                        default=80)
    parser.add_argument("--calibration-amplitudes", type=parse_integer_list,
                        default=parse_integer_list("8,16,24,32,48,64,96,120"))
    parser.add_argument("--pilot-block-repeats", type=int, default=8)
    parser.add_argument("--precoding-trials", type=int, default=3)
    parser.add_argument("--precoding-amplitudes", type=parse_integer_list,
                        default=parse_integer_list("8,16,24,32,48"))
    parser.add_argument("--seed", type=int, default=20260915)
    args = parser.parse_args()
    validate_args(parser, args)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    mode = "he100" if args.execute else "digital"
    out = args.output_root / (stamp + "_" + args.run_label +
                              "_UPA128_" + mode)
    names = (
        "00_conditions", "01_codebook", "02_channel", "03_digital",
        "04_query_program", "05_query_mvm", "06_precoder_program",
        "07_precoding", "08_rate")
    dirs = {name: out / name for name in names}
    for folder in dirs.values():
        folder.mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, out / Path(__file__).name)
    matlab_source = SCRIPT_DIR / MATLAB_SOURCE_NAME
    if matlab_source.is_file():
        actual_matlab_hash = file_sha256(matlab_source)
        shutil.copy2(matlab_source, out / MATLAB_SOURCE_NAME)
    else:
        actual_matlab_hash = None
    parameter_record = dict(vars(args))
    parameter_record["output_root"] = str(args.output_root)
    parameter_record["codebook_cache"] = str(args.codebook_cache)
    metadata = {
        "status": "started",
        "started_at": datetime.now().isoformat(),
        "version": VERSION,
        "run_label": args.run_label,
        "mode": mode,
        "script_sha256": file_sha256(__file__),
        "expected_matlab_sha256": MATLAB_SOURCE_SHA256,
        "actual_adjacent_matlab_sha256": actual_matlab_hash,
        "chip_id": args.chip_id,
        "query_addresses": QUERY_ADDR,
        "precoder_addresses": PRECODER_ADDR,
        "parameters": parameter_record,
    }
    write_json(dirs["00_conditions"] / "metadata.json", metadata)
    try:
        model = build_digital_model(args, dirs)
        print("DIGITAL_USERS_ZERO_BASED=%s" %
              model["digital_users"].tolist(), flush=True)
        print("DIGITAL_CODES_ZERO_BASED=%s" %
              model["digital_codes"].tolist(), flush=True)
        print("DIGITAL_SUM_RATE=%.12f" %
              model["digital_rate"]["sum_rate_bps_per_hz"], flush=True)
        print("QPSK_PAYLOAD_RANK=%d (not used for 8-column inversion)" %
              model["digital_summary"]["qpsk_symbol_matrix_rank"],
              flush=True)
        if args.execute:
            final = hardware_experiment(model, dirs, args)
            print("FINAL_SUMMARY=" + json.dumps(final, ensure_ascii=False),
                  flush=True)
        else:
            write_json(out / "summary.json", {
                "status": "digital_complete",
                "digital_reference": model["digital_summary"],
                "hardware_executed": False,
            })
            print("DIGITAL_RUN_COMPLETE add --execute only on HE-100",
                  flush=True)
        metadata["status"] = "complete"
    except Exception as error:
        metadata["status"] = "failed"
        metadata["error"] = "%s: %s" % (type(error).__name__, error)
        raise
    finally:
        metadata["completed_at"] = datetime.now().isoformat()
        write_json(dirs["00_conditions"] / "metadata.json", metadata)
        print("RESULT_DIR=%s" % out, flush=True)


if __name__ == "__main__":
    main()
