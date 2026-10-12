"""Gold users/codes for tb_s2_kernel: swap_pass=1, leakage over K=8."""
from pathlib import Path
import numpy as np


def mround(x):
    x = np.asarray(x)
    return np.sign(x) * np.floor(np.abs(x) + 0.5)


def slnr_metric_q(ps, noise_power, q_bits):
    q = 1 << q_bits
    s = np.maximum(ps, 0)
    leak = np.maximum(s.sum(0, keepdims=True) - s, 0)
    return (s * q) // np.maximum(leak + max(1, int(mround(noise_power))), 1)


def assign_codes(p, users, alpha, noise_power, q_bits):
    ps, q = p[users], 1 << q_bits
    k, nc = ps.shape
    metric = slnr_metric_q(ps, noise_power, q_bits).astype(float)
    codes, values = np.zeros(k, int), np.zeros(k)
    opened, used, avail = np.ones(k, bool), np.zeros(nc, bool), np.ones(nc, bool)
    alpha_q = int(mround(alpha ** 2 * q))
    for _ in range(k):
        masked = np.where(opened[:, None] & avail[None, :], metric, -np.inf)
        if not np.isfinite(masked.max()):
            avail = ~used if (~used).any() else np.ones(nc, bool)
            masked = np.where(opened[:, None] & avail[None, :], metric, -np.inf)
        row, col = np.unravel_index(np.argmax(masked.ravel(order="F")), masked.shape, order="F")
        codes[row], values[row] = col, max(masked[row, col], 0)
        opened[row], used[col] = False, True
        if ps[row, col] > 0:
            avail[ps[row] * q >= alpha_q * ps[row, col]] = False
        avail[used] = False
        if opened.any() and not avail.any():
            avail = ~used if (~used).any() else np.ones(nc, bool)
    return codes, float(np.log2(1 + values / q).sum())


def slnr_swap_select(p, k, alpha, noise_power, max_pass, q_bits):
    p = np.nan_to_num(np.maximum(p, 0), nan=0.0, posinf=0.0)
    users = np.argsort(-p.max(1), kind="stable")[:k]
    codes, score = assign_codes(p, users, alpha, noise_power, q_bits)
    for _ in range(max(0, int(mround(max_pass)))):
        improved = False
        for pos in range(k):
            best_s, best_u, best_c = score, users, codes
            for c in range(p.shape[0]):
                if c in users:
                    continue
                trial = users.copy()
                trial[pos] = c
                tc, ts = assign_codes(p, trial, alpha, noise_power, q_bits)
                if ts > best_s + 1e-10:
                    best_s, best_u, best_c = ts, trial, tc
            if best_s > score + 1e-10:
                score, users, codes, improved = best_s, best_u, best_c, True
        if not improved:
            break
    return users, codes, score


def read_hex_signed(path, bits):
    lim = 1 << (bits - 1)
    out = []
    for line in Path(path).read_text().splitlines():
        s = line.strip()
        if not s or s.startswith("//"):
            continue
        v = int(s, 16)
        if v >= lim:
            v -= 1 << bits
        out.append(v)
    return np.array(out, np.int64)


def main():
    root = Path(__file__).resolve().parents[1]
    vec = root / "sim" / "vectors"
    B, NT, NC, K = 16, 128, 128, 8
    hr = read_hex_signed(vec / "h_real.mem", 8).reshape(B, NT)
    hi = read_hex_signed(vec / "h_imag.mem", 8).reshape(B, NT)
    fr = read_hex_signed(vec / "codebook_real.mem", 4).reshape(NT, NC)
    fi = read_hex_signed(vec / "codebook_imag.mem", 4).reshape(NT, NC)
    mac_r = hr @ fr - hi @ fi
    mac_i = hr @ fi + hi @ fr
    p = mac_r * mac_r + mac_i * mac_i
    users, codes, score = slnr_swap_select(p, K, 0.8, 2848, 1, 16)
    print("users", users.tolist())
    print("codes", codes.tolist())
    print("score", score)
    lines = [
        "// v2 gold: swap_pass=1, leakage over K=8, full-int |HF|^2. 1-based.",
        "localparam [31:0] ALPHA2Q = 32'd41943;",
        "localparam [31:0] NOISE_Q = 32'd2848;",
    ]
    for i, u in enumerate(users):
        lines.append(f"localparam [3:0] EXP2_U{i} = 4'd{int(u)+1};")
    for i, c in enumerate(codes):
        lines.append(f"localparam [6:0] EXP2_C{i} = 7'd{int(c)+1};")
    out = root / "sim" / "tb2_expected_v2.vh"
    out.write_text("\n".join(lines) + "\n", encoding="ascii")
    print("wrote", out)


if __name__ == "__main__":
    main()
