"""
BF_Memristor
主流程: 1) 量化 H(8bit)  2) 量化码本并写入忆阻器(int4)  3) 量化 H × 码本 MVM
之后: scale + |HF|^2 + SLNR 选择
默认使用第二块 RRAM: SDKArray(chip_id=1)
"""

from pathlib import Path
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pdb

# boshushuxing -> Simple_MVM -> He-100_Demo
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

try:
    from He100_sdk.sdk_array_newsystem import SDKArray  # type: ignore
    _HAS_HW = True
except ImportError:
    _HAS_HW = False
    SDKArray = None

# 第二块 RRAM（索引从 0 起：0=第一块，1=第二块）
DEFAULT_CHIP_ID = 1

_DTYPE = {0: (-1, 1), 1: (-2, 1), 2: (-4, 3), 3: (-8, 7),
          4: (-16, 15), 5: (-32, 31), 6: (-64, 63), 7: (-128, 127)}


# ===================== HE-100 忆阻器接口 =====================
class MemristorArrayHE100:
    ROWS, COLS, W_MIN, W_MAX = 576, 128, -8, 7

    def __init__(self, use_hw=None, chip_id=DEFAULT_CHIP_ID):
        self.chip_id = int(chip_id)
        self.use_hw = _HAS_HW if use_hw is None else bool(use_hw)
        if self.use_hw and not _HAS_HW:
            raise RuntimeError("未找到 He100_sdk")
        self._sdk = SDKArray(self.chip_id) if self.use_hw else None
        self._w = np.zeros((self.ROWS, self.COLS), np.int8)

    def _addr(self, addr):
        y, x, h, w = map(int, addr)
        if h < 1 or w < 1 or y + h > self.ROWS or x + w > self.COLS or y < 0 or x < 0:
            raise ValueError(f"addr invalid: {addr}")
        return y, x, h, w

    def set_weight_int4(self, weight, addr, prog_cycle=40):
        # [Exp2-t5] SDK 默认 prog_cycle=40；旧封装默认为 1（编程不充分）
        y, x, h, w = self._addr(addr)
        weight = np.clip(np.asarray(weight, np.int32), self.W_MIN, self.W_MAX).astype(np.int8)
        if weight.shape != (h, w):
            raise ValueError(f"weight shape {weight.shape} != ({h},{w})")
        if self.use_hw:
            self._sdk.set_weight_int4(weight=weight, addr=addr, prog_cycle=prog_cycle, verbose=0)
        self._w[y:y + h, x:x + w] = weight

    def get_weight_int4(self, addr):
        y, x, h, w = self._addr(addr)
        if self.use_hw:
            return np.asarray(self._sdk.get_weight_int4(addr=addr, verbose=0))
        return self._w[y:y + h, x:x + w].copy()

    def calculate(self, xin, addr, it_time=1, data_type=7, expand_mode=1):
        """xin: (h,) 或 (B,h)，默认 int8 输入。"""
        y, x, h, w = self._addr(addr)
        xin = np.asarray(xin, np.int32)
        if (xin.ndim == 1 and xin.shape[0] != h) or (xin.ndim == 2 and xin.shape[1] != h):
            raise ValueError("input shape must be (h,) or (B,h)")
        lo, hi = _DTYPE[7 if data_type == -1 else data_type]
        xin = np.clip(xin, lo, hi)
        if self.use_hw:
            xx = xin if xin.ndim == 2 else xin[None, :]
            out = np.asarray(
                self._sdk.calculate(xx, addr, it_time=it_time, data_type=data_type, expand_mode=expand_mode),
                np.int32,
            )
            return out if xin.ndim == 2 else out[0]
        W = self._w[y:y + h, x:x + w].astype(np.int64)
        xx = xin if xin.ndim == 2 else xin[None, :]
        if expand_mode == 0:
            acc = xx.astype(np.int64) @ W
        else:
            n = max(int(np.ceil(np.log2(max(abs(lo), abs(hi)) + 1e-12))), 1)
            acc = np.zeros((xx.shape[0], W.shape[1]), np.int64)
            for b in range(n):
                plane = ((np.abs(xx) >> b) & 1).astype(np.int64)
                signed = np.where(xx > 0, plane, np.where(xx < 0, -plane, 0))
                acc += (signed @ W) << b
        # CPU 路径不做 it_time 缩放；it_time 仅用于硬件积分
        return acc.astype(np.int32) if xin.ndim == 2 else acc[0].astype(np.int32)


# ===================== 量化 =====================
def mround(x):
    x = np.asarray(x)
    return np.sign(x) * np.floor(np.abs(x) + 0.5)


def quantize_complex(x, bits, scale=None):
    lim = (1 << (bits - 1)) - 1
    if scale is None:
        scale = max(np.abs(x.real).max(), np.abs(x.imag).max()) / lim + np.finfo(float).eps
    return {
        "real": np.clip(mround(x.real / scale), -lim, lim).astype(np.int32),
        "imag": np.clip(mround(x.imag / scale), -lim, lim).astype(np.int32),
        "scale": float(scale),
    }


# ===================== Part1: 写码本 + MVM =====================
def store_codebook(array, Fr, Fi, prog_cycle=40):
    """量化后的码本 Fr/Fi 写入忆阻器。返回 addr。"""
    nt, nc = Fr.shape
    addr_fr, addr_fi = [0, 0, nt, nc], [nt, 0, nt, nc]
    array.set_weight_int4(Fr, addr_fr, prog_cycle=prog_cycle)
    array.set_weight_int4(Fi, addr_fi, prog_cycle=prog_cycle)
    return addr_fr, addr_fi


def calculate_tiled(array, x, addr, it_time=1, expand_mode=1, seg_h=None, col_w=None):
    """按 addr 窗做 MVM；可把行切段相加、列切块拼接。[Exp2-D1]
    seg_h=满高、col_w=满宽 时退化为一次 calculate。
    """
    y0, x0, h, w = [int(v) for v in addr]
    xx = np.asarray(x, np.int32)
    squeeze = xx.ndim == 1
    if squeeze:
        xx = xx[None, :]
    if xx.shape[1] != h:
        raise ValueError(f"input width {xx.shape[1]} != addr h {h}")
    sh = int(h if not seg_h else min(seg_h, h))
    cw = int(w if not col_w else min(col_w, w))
    if sh < 1 or cw < 1:
        raise ValueError(f"seg_h/col_w invalid: {sh}, {cw}")
    out = np.zeros((xx.shape[0], w), np.int64)
    ranges = []
    for j in range(0, w, cw):
        wc = min(cw, w - j)
        acc = np.zeros((xx.shape[0], wc), np.int64)
        for r in range(0, h, sh):
            hr = min(sh, h - r)
            piece = np.asarray(
                array.calculate(xx[:, r:r + hr], [y0 + r, x0 + j, hr, wc],
                                it_time, 7, expand_mode),
                dtype=np.int64,
            )
            if piece.ndim == 1:
                piece = piece[None, :]
            acc += piece
            ranges.append((int(piece.min()), int(piece.max())))
        out[:, j:j + wc] = acc
    lo = min(a[0] for a in ranges)
    hi = max(a[1] for a in ranges)
    print(f"  tiled addr={addr} seg_h={sh} col_w={cw} n_tiles={len(ranges)} range=[{lo},{hi}]")
    return out[0] if squeeze else out


def mvm_hf(array, Hr, Hi, addr_fr, addr_fi, it_time=1, expand_mode=1,
           seg_h=None, col_w=None):
    """
    量化 H 与已存储码本做复 MVM:
      mac_r = Hr@Fr - Hi@Fi
      mac_i = Hr@Fi + Hi@Fr
    输入固定 data_type=7 (int8)。
    [Exp2-D1] seg_h/col_w 切窗；None 或等于窗高/宽 = 旧整窗。
    """
    calc = lambda x, a: calculate_tiled(
        array, x, a, it_time, expand_mode, seg_h=seg_h, col_w=col_w)
    yr_fr, yi_fi = calc(Hr, addr_fr), calc(Hi, addr_fi)
    yr_fi, yi_fr = calc(Hr, addr_fi), calc(Hi, addr_fr)
    return (yr_fr.astype(np.int64) - yi_fi.astype(np.int64),
            yr_fi.astype(np.int64) + yi_fr.astype(np.int64))


# ===================== Part2: scale + |·|² + SLNR =====================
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
                trial = users.copy(); trial[pos] = c
                tc, ts = assign_codes(p, trial, alpha, noise_power, q_bits)
                if ts > best_s + 1e-10:
                    best_s, best_u, best_c = ts, trial, tc
            if best_s > score + 1e-10:
                score, users, codes, improved = best_s, best_u, best_c, True
        if not improved:
            break
    return users, codes, score


# ===================== 信道（UMi） =====================
def steering(nt, u):
    return np.exp(1j * np.pi * np.arange(nt) * np.clip(u, -0.999, 0.999)) / np.sqrt(nt)


def pathloss(d2d, d3d, fc, h_bs, h_ut, is_los, rng):
    d2d, d3d, fg = max(d2d, 10), max(d3d, 10), fc / 1e9
    d_bp = 4 * max(h_bs - 1, 0.1) * max(h_ut - 1, 0.1) * fc / 3e8
    pl1 = 32.4 + 21 * np.log10(d3d) + 20 * np.log10(fg)
    pl2 = 32.4 + 40 * np.log10(d3d) + 20 * np.log10(fg) - 9.5 * np.log10(d_bp ** 2 + (h_bs - h_ut) ** 2)
    pl_los = pl1 if d2d <= d_bp else pl2
    if is_los:
        return pl_los + 4 * rng.normal()
    return max(pl_los, 35.3 * np.log10(d3d) + 22.4 + 21.3 * np.log10(fg) - 0.3 * (h_ut - 1.5)) + 7.82 * rng.normal()


def umi_sc_channel(b, nt, fc, cfg, rng):
    r = np.sqrt(cfg["d_min"] ** 2 + (cfg["d_max"] ** 2 - cfg["d_min"] ** 2) * rng.random(b))
    az = (rng.random(b) - 0.5) * np.deg2rad(cfg["sector_deg"])
    pos = np.c_[r * np.cos(az), r * np.sin(az)]
    d2d = np.linalg.norm(pos, axis=1)
    h = np.zeros((b, nt), complex)
    is_los, pl_db = np.zeros(b, bool), np.zeros(b)
    for k in range(b):
        d3d = np.hypot(d2d[k], cfg["h_bs"] - cfg["h_ut"])
        d = max(d2d[k], 1.0)
        p_los = min(18 / d, 1) * (1 - np.exp(-d / 36)) + np.exp(-d / 36)
        is_los[k] = rng.random() < p_los
        pl_db[k] = pathloss(d2d[k], d3d, fc, cfg["h_bs"], cfg["h_ut"], is_los[k], rng)
        beta = 10 ** (-pl_db[k] / 10)
        npath = max(int(rng.integers(cfg["l_min"], cfg["l_max"] + 1)) - int(is_los[k]), 1)
        tau_rms, ang_std = (80e-9, np.deg2rad(8)) if is_los[k] else (250e-9, np.deg2rad(25))
        tau = np.sort(-tau_rms * np.log(np.maximum(rng.random(npath), np.finfo(float).tiny)))
        pw = np.exp(-tau / tau_rms) * 10 ** (0.3 * rng.normal(size=npath))
        pw /= max(pw.sum(), np.finfo(float).eps)
        az0, sc = np.arctan2(pos[k, 1], pos[k, 0]), 1.0
        if is_los[k]:
            rk = 10 ** 0.9
            sc = 1 / (rk + 1)
            h[k] += np.sqrt(beta * nt * rk / (rk + 1)) * np.exp(-1j * 2 * np.pi * d3d * fc / 3e8) * steering(nt, np.sin(az0))
        for delay, g in zip(tau, pw):
            a = (rng.normal() + 1j * rng.normal()) / np.sqrt(2)
            u = np.sin(az0 + ang_std * rng.normal())
            h[k] += np.sqrt(beta * nt * sc * g) * a * np.exp(-1j * 2 * np.pi * fc * delay) * steering(nt, u)
    return h, {"d2d": d2d, "is_los": is_los}


def calc_sum_rate(h, w, noise_w, p_stream_w):
    p = np.abs(h @ w) ** 2
    return float(np.log2(1 + p_stream_w * np.diag(p) / (p_stream_w * (p.sum(1) - np.diag(p)) + noise_w)).sum())


# ===================== 主程序 =====================
def save_mac_r(mac_r, tag, out_dir="."):
    """保存 mac_r 为 npy/csv，并生成热力图。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    mac_r = np.asarray(mac_r)
    stem = f"mac_r_{tag}"
    npy_path = out / f"{stem}.npy"
    csv_path = out / f"{stem}.csv"
    png_path = out / f"{stem}.png"
    np.save(npy_path, mac_r)
    np.savetxt(csv_path, mac_r, delimiter=",", fmt="%d")

    fig, ax = plt.subplots(figsize=(6.2, 4.2), layout="constrained")
    im = ax.imshow(mac_r, aspect="auto", origin="upper", cmap="coolwarm")
    fig.colorbar(im, ax=ax, label="mac_r")
    ax.set(xlabel="Codeword", ylabel="User", title=f"mac_r ({tag})")
    fig.savefig(png_path, dpi=300, facecolor="white")
    plt.close(fig)
    print(f"saved {npy_path.name}, {csv_path.name}, {png_path.name}  shape={mac_r.shape}")
    return npy_path, csv_path, png_path


def run_simulation(output="BF_Memristor_response_map.png", seed=1, use_hw=None,
                   it_time=1, chip_id=DEFAULT_CHIP_ID, out_dir=".", tag=None,
                   nb_h=None, nb_w=None, nb_slnr=None, prog_cycle=40,
                   seg_h=None, col_w=None):
    # nt = nc = 128
    nt = nc = 128
    B, K, alpha, swap_pass = 16, 8, 0.8, 1
    # [Exp2-t4] 量化位宽可由调用方传入；默认保持组 A 粗量化 2/2
    nb_h, nb_w, nb_slnr = 8, 2, 16          # 信道 8bit，码本/权重 4bit
    # nb_h, nb_w, nb_slnr = 2, 2, 16          # 信道 8bit，码本/权重 4bit
    if nb_h is None:
        nb_h = 2
    if nb_w is None:
        nb_w = 2
    if nb_slnr is None:
        nb_slnr = 16
    fc, bw, nf_db, ptx_dbm = 3.5e9, 20e6, 9, 30
    p_stream_w = 10 ** ((ptx_dbm - 30) / 10) / K
    noise_w = 10 ** (((-174 + 10 * np.log10(bw) + nf_db) - 30) / 10)
    cfg = dict(h_bs=10, h_ut=1.5, d_min=10, d_max=250, sector_deg=120, l_min=1, l_max=8)
    rng = np.random.default_rng(seed)
    array = MemristorArrayHE100(use_hw=use_hw, chip_id=chip_id)
    if tag is None:
        tag = "rram" if array.use_hw else "cpu"

    # ---- 生成浮点 H、码本 ----
    H, ch = umi_sc_channel(B, nt, fc, cfg, rng)
    u = -1 + 2 * np.arange(nc) / nc
    F = np.exp(-1j * np.pi * np.arange(nt)[:, None] * u) / np.sqrt(nt)

    # ---- 步骤1: 量化信道 H (8bit) ----
    Hq = quantize_complex(H, nb_h)
    Hr, Hi, Sh = Hq["real"], Hq["imag"], Hq["scale"]

    # ---- 步骤2: 量化码本并写入忆阻器 (int4) ----
    Fq = quantize_complex(F, nb_w)
    Fr, Fi, Scb = Fq["real"], Fq["imag"], Fq["scale"]
    np.save("Fr.npy", Fr)
    np.save("Fi.npy", Fi)
    np.save("Scb.npy", Scb)
    addr_fr, addr_fi = store_codebook(array, Fr, Fi, prog_cycle=prog_cycle)

    # ---- 步骤3: 量化 H 与码本做 MVM ----
    mac_r, mac_i = mvm_hf(array, Hr, Hi, addr_fr, addr_fi, it_time=it_time,
                          seg_h=seg_h, col_w=col_w)
    save_mac_r(mac_r, tag=tag, out_dir=out_dir)
    power_int = mac_r ** 2 + mac_i ** 2
    # pdb.set_trace()

    # ---- 步骤4: scale + SLNR 选择 ----
    scale2 = (Sh * Scb) ** 2
    noise_int = max(1, int(mround(noise_w / max(p_stream_w * scale2, np.finfo(float).eps))))
    users, codes, score = slnr_swap_select(power_int, K, alpha, noise_int, swap_pass, nb_slnr)
    power_sel = power_int[users, codes]
    power_w = p_stream_w * power_sel.astype(np.float64) * scale2

    w = (Fr[:, codes] + 1j * Fi[:, codes]) * Scb
    w /= np.maximum(np.linalg.norm(w, axis=0, keepdims=True), np.finfo(float).eps)
    sum_rate = calc_sum_rate(H[users], w, noise_w, p_stream_w)

    print(f"UMi: d={ch['d2d'].min():.1f}-{ch['d2d'].max():.1f}m, LOS {ch['is_los'].sum()}/{B}")
    print(f"Nb_h={nb_h}, Nb_w={nb_w}, Sh={Sh:.3e}, Scb={Scb:.3e}, "
          f"backend={'hw' if array.use_hw else 'sim'}, chip_id={array.chip_id}, "
          f"prog_cycle={prog_cycle}, seg_h={seg_h}, col_w={col_w}")
    print("Stream  User  Code  P_int              P_W")
    for i, (u_, c, pi, pw) in enumerate(zip(users, codes, power_sel, power_w), 1):
        print(f"{i:6d} {u_+1:5d} {c+1:5d} {pi:17d} {pw:19.6e}")
    print(f"SLNR score={score:.4f}, sum-rate={sum_rate:.4f} bps/Hz")

    fig, ax = plt.subplots(figsize=(5.5, 3.15), layout="constrained")
    im = ax.imshow(10 * np.log10(power_int + np.finfo(float).eps), aspect="auto", origin="upper", cmap="viridis")
    ax.scatter(codes, users, s=38, facecolors="none", edgecolors="#d9231f", linewidths=1.2)
    fig.colorbar(im, ax=ax, label=r"$10\log_{10}|HF|^2$")
    ax.set(xlabel="Codeword", ylabel="User", title=f"BF Memristor ({tag})")
    fig.savefig(Path(out_dir) / Path(output).name, dpi=600, facecolor="white")
    plt.close(fig)

    return dict(selected_users=users + 1, selected_codes=codes + 1, slnr_score=score,
                sum_rate=sum_rate, P_int=power_int, Pr_int=mac_r, Pi_int=mac_i,
                Hr_int=Hr, Hi_int=Hi, Fr_int=Fr, Fi_int=Fi, Sh=Sh, Scb=Scb,
                noise_power_int=noise_int)


def save_mac_r_compare(cpu_mac, rram_mac, out_dir=".", tag="cpu_vs_rram"):
    """CPU / RRAM mac_r 并排 + 差分可视化。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cpu_mac = np.asarray(cpu_mac)
    rram_mac = np.asarray(rram_mac)
    diff = rram_mac.astype(np.int64) - cpu_mac.astype(np.int64)
    shared = max(abs(cpu_mac).max(), abs(rram_mac).max(), 1)
    dlim = max(abs(diff).max(), 1)

    fig, axes = plt.subplots(1, 3, figsize=(12.5, 3.8), layout="constrained")
    specs = (
        (axes[0], cpu_mac, "mac_r CPU", "coolwarm", -shared, shared),
        (axes[1], rram_mac, "mac_r RRAM", "coolwarm", -shared, shared),
        (axes[2], diff, "RRAM - CPU", "RdBu_r", -dlim, dlim),
    )
    for ax, mat, title, cmap, vmin, vmax in specs:
        im = ax.imshow(mat, aspect="auto", origin="upper", cmap=cmap, vmin=vmin, vmax=vmax)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        ax.set(xlabel="Codeword", ylabel="User", title=title)
    png = out / f"mac_r_{tag}.png"
    fig.savefig(png, dpi=300, facecolor="white")
    plt.close(fig)
    print(f"saved {png.name}  max|diff|={np.abs(diff).max()} nonzero_rram={np.count_nonzero(rram_mac)}")
    return png


if __name__ == "__main__":
    out_dir = Path("beamforming")
    out_dir.mkdir(parents=True, exist_ok=True)

    # CPU：无 it_time 缩放，只跑一次作参考
    print("=" * 60)
    print("CPU (no it_time scale)")
    print("=" * 60)
    cpu = run_simulation(
        output="BF_Memristor_cpu.png",
        use_hw=False, chip_id=DEFAULT_CHIP_ID, it_time=1,
        out_dir=out_dir, tag="cpu",
    )

    # RRAM：试积分时间 10 / 14
    for it in (10, 14):
        print("=" * 60)
        print(f"RRAM it_time={it}, chip_id={DEFAULT_CHIP_ID}")
        print("=" * 60)
        rram = run_simulation(
            output=f"BF_Memristor_rram_it{it}.png",
            use_hw=True, chip_id=DEFAULT_CHIP_ID, it_time=it,
            out_dir=out_dir, tag=f"rram_it{it}",
        )

        save_mac_r_compare(
            cpu["Pr_int"], rram["Pr_int"],
            out_dir=out_dir, tag=f"cpu_vs_rram_it{it}",
        )

        print(f"[it={it}] CPU sum-rate={cpu['sum_rate']:.4f}  "
              f"RRAM sum-rate={rram['sum_rate']:.4f}  "
              f"RRAM mac_r nonzero={np.count_nonzero(rram['Pr_int'])}")

