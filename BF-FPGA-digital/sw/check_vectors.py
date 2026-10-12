"""Check archive mem + Python SLNR (swap=0) vs tb2_expected.vh."""
from pathlib import Path
import numpy as np
import sys

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from BF_Memristor_shuzi import slnr_swap_select

vec = Path(__file__).resolve().parents[1] / "sim" / "vectors"
B, NT, NC, K = 16, 128, 128, 8

def load_hex(path, bits, signed=True):
    vals = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        v = int(line, 16)
        if signed and v >= (1 << (bits - 1)):
            v -= 1 << bits
        vals.append(v)
    return np.array(vals, np.int64)

Hr = load_hex(vec / "h_real.mem", 8).reshape(B, NT)
Hi = load_hex(vec / "h_imag.mem", 8).reshape(B, NT)
Fr = load_hex(vec / "codebook_real.mem", 4).reshape(NT, NC)
Fi = load_hex(vec / "codebook_imag.mem", 4).reshape(NT, NC)
mac_r = Hr @ Fr - Hi @ Fi
mac_i = Hr @ Fi + Hi @ Fr
power = mac_r * mac_r + mac_i * mac_i
users, codes, score = slnr_swap_select(power, K, 0.8, 2848, 0, 16)
print("python 0-based users", users.tolist())
print("python 0-based codes", codes.tolist())
print("expected 1-based users 8 10 5 2 16 7 13 9")
print("expected 1-based codes 4 6 59 38 54 84 8 5")
print("match users", list(users + 1) == [8, 10, 5, 2, 16, 7, 13, 9])
print("match codes", list(codes + 1) == [4, 6, 59, 38, 54, 84, 8, 5])
print("score", score)
