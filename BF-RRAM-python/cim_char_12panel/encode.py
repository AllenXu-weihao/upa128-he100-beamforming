"""Endpoint-pair encode and write-read metrics. No SDK."""
import numpy as np

DECODE_UNCERTAIN = 99


def encode_endpoint(q):
    q = np.asarray(q, dtype=np.int8)
    if q.ndim != 2 or not np.all(np.isin(q, (-1, 0, 1))):
        raise ValueError("q must be a 2-D ternary matrix in {-1,0,1}")
    out = np.full((q.shape[0], q.shape[1] * 2), -8, dtype=np.int8)
    out[:, 0::2][q > 0] = 7
    out[:, 1::2][q < 0] = 7
    return out


def pair_difference(endpoint):
    endpoint = np.asarray(endpoint)
    return endpoint[:, 0::2].astype(np.int16) - endpoint[:, 1::2].astype(np.int16)


def decode_difference(difference, positive_threshold=10, zero_threshold=5):
    difference = np.asarray(difference, dtype=np.int16)
    out = np.full(difference.shape, DECODE_UNCERTAIN, dtype=np.int8)
    out[difference > positive_threshold] = 1
    out[np.abs(difference) < zero_threshold] = 0
    out[difference < -positive_threshold] = -1
    return out


def weight_metrics(actual, target_q, positive_threshold=10, zero_threshold=5):
    actual = np.asarray(actual)
    target_q = np.asarray(target_q, dtype=np.int8)
    diff = pair_difference(actual)
    target_diff = target_q.astype(np.int16) * 15
    decoded = decode_difference(diff, positive_threshold, zero_threshold)
    continuous = diff.astype(np.float64) / 15.0
    error = continuous - target_q.astype(np.float64)
    denom = max(float(np.mean(target_q.astype(np.float64) ** 2)), 1e-15)
    correct = decoded == target_q
    uncertain = decoded == DECODE_UNCERTAIN
    return {
        "logical_correct_rate": float(np.mean(correct)),
        "uncertain_rate": float(np.mean(uncertain)),
        "logical_fail_rate": float(np.mean(~correct)),
        "continuous_mae": float(np.mean(np.abs(error))),
        "continuous_nrmse": float(np.sqrt(np.mean(error ** 2) / denom)),
        "exact_cell_error_rate": float(np.mean(
            np.asarray(actual) != encode_endpoint(target_q))),
        "pair_error_rate": float(np.mean(diff != target_diff)),
        "difference": diff,
        "continuous": continuous,
        "error": error,
        "decoded": decoded,
    }


def random_ternary(rows, pairs, rng):
    return rng.choice(np.array([-1, 0, 1], dtype=np.int8), size=(rows, pairs))


def nrmse(reference, estimate):
    ref = np.asarray(reference, dtype=np.float64)
    est = np.asarray(estimate, dtype=np.float64)
    denom = max(float(np.sqrt(np.mean(ref ** 2))), 1e-12)
    return float(np.sqrt(np.mean((est - ref) ** 2)) / denom)


def correlation(reference, estimate):
    a = np.asarray(reference, dtype=np.float64).ravel()
    b = np.asarray(estimate, dtype=np.float64).ravel()
    a = a - a.mean()
    b = b - b.mean()
    den = float(np.linalg.norm(a) * np.linalg.norm(b))
    if den < 1e-12:
        return 0.0
    return float(np.dot(a, b) / den)


def fit_gain(train_y, train_gold):
    y = np.asarray(train_y, dtype=np.float64).ravel()
    g = np.asarray(train_gold, dtype=np.float64).ravel()
    design = np.column_stack((y, np.ones(y.size)))
    slope, intercept = np.linalg.lstsq(design, g, rcond=None)[0]
    return float(slope), float(intercept)


def apply_gain(y, slope, intercept):
    return slope * np.asarray(y, dtype=np.float64) + intercept
