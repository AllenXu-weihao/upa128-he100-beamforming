"""Summarize saved stage2 sweep without hardware access."""
import json
import sys
from collections import defaultdict
from pathlib import Path

root = Path(sys.argv[1])
rows = json.loads((root / "report.json").read_text())
grouped = defaultdict(list)
for row in rows:
    grouped[(row["peak"], row["it_time"])].append(row)
summary = []
keys = [
    "target_global_val_nrmse", "readback_global_val_nrmse",
    "target_per_column_val_nrmse", "readback_per_column_val_nrmse",
    "repeat_std_digital",
]
for (peak, it_time), values in sorted(grouped.items()):
    item = {"peak": peak, "it_time": it_time}
    for key in keys:
        item[key] = sum(v[key] for v in values) / len(values)
    summary.append(item)
best = {}
for peak in sorted({r["peak"] for r in summary}):
    candidates = [r for r in summary if r["peak"] == peak]
    best[str(peak)] = min(candidates, key=lambda r: r["target_per_column_val_nrmse"])
result = {"joint_Fr_Fi": summary, "best_by_peak": best}
(root / "joint_summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps({"best_by_peak": best}, indent=2))
