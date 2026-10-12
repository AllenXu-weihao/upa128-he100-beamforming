"""Frozen knobs and call budget for the 12-panel CIM characterization.

One write, then readout/MVM. Default is dry-run.
Physical cell is signed int4 [-8, 7]; this campaign only programs endpoints.
ROW_CHUNK is an SDK implementation split, not a paper knob — do not sweep it.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent

CHIP_ID = 1
ADC_CAL_EN = 0
PROG_CYCLE = 480
DATA_TYPE = 7
EXPAND_MODE = 1
SEED = 20260923

# 64 rows x 64 differential pairs (physical 64 x 128 int4).
ADDR = [0, 0, 64, 128]
ROWS, COLS = ADDR[2], ADDR[3]
PAIRS = COLS // 2

PROBE_ADDR = [0, 0, 64, 128]
PROBE_ROWS, PROBE_COLS = PROBE_ADDR[2], PROBE_ADDR[3]

# Frozen SDK row split. Not plotted, not swept.
ROW_CHUNK = 8

IT_TIMES = (2, 4, 6, 8)
AMPLITUDES = (8, 16, 32, 64, 96)
OPERATING = dict(it_time=8, peak=32)

IT_NVEC = 32
IT_REPEATS = 2
ADC_NVEC = 16
AMP_NVEC = 16
AMP_REPEATS = 2
MVM_TRAIN = 32
MVM_VAL = 32
MVM_REPEATS_ANTI = 2
MVM_REPEATS_UNI = 2
READBACKS = 3

ARCHIVE_UPA128 = (
    ROOT / "板上代码" / "20260915_2205_UPA128_HE100_915_1完整复现"
    / "01_UPA128_部署与结果" / "UPA128_HE100_results"
    / "20260915_213332_003759_20260915_1_UPA128_he100"
)

# Physical windows on chip_id=1. Do not use Fr/Fi application names on figures.
ARCHIVE_WINDOWS = (
    ("W0", "Fr0", [0, 0, 128, 128]),
    ("W1", "Fi0", [128, 0, 128, 128]),
    ("W2", "Fr1", [256, 0, 128, 128]),
    ("W3", "Fi1", [384, 0, 128, 128]),
)

STAGE2_TABULATED = {
    "source": "BF-RRAM-python/阶段2_加电压读出_实验总结.md",
    "chip_id": 1,
    "date": "2026-09-11",
    "it_time_note": "global-cal NRMSE: it_time=8 better than 9-12 on high-amplitude inputs",
    "operating_rail_pct": 0.0122,
    "antipodal_nrmse_pct": {"unipolar": 36.6144, "antipodal": 15.5840},
}


def n_segments(rows, chunk=ROW_CHUNK):
    return (int(rows) + int(chunk) - 1) // int(chunk)


def calculate_budget(rows=ROWS, probe_rows=PROBE_ROWS):
    pseg = n_segments(probe_rows)
    segs = n_segments(rows)
    calculate = {
        "B1_it_time": len(IT_TIMES) * IT_REPEATS * pseg,
        "C_train_antipodal": segs * 2 * MVM_REPEATS_ANTI,
        "C_val_antipodal": segs * 2 * MVM_REPEATS_ANTI,
    }
    return {
        "set_weight_int4": 1,
        "get_weight_int4": 1 + READBACKS,
        "calculate": calculate,
        "calculate_total": int(sum(calculate.values())),
        "sessions": 1,
        "wall_clock_min": "8-20",
        "row_chunk_frozen": ROW_CHUNK,
        "notes": [
            "Phase A writes once (64x64 pairs = %dx%d cells, prog_cycle=%d)." % (
                ROWS, COLS, PROG_CYCLE),
            "ROW_CHUNK=%d frozen. Fig.2 is Pearson r vs it_time only." % ROW_CHUNK,
            "B and C are --no-program after the one write.",
        ],
        "probe_rows": probe_rows,
        "rows": rows,
        "cols": COLS,
        "pairs": PAIRS,
    }
