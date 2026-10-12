"""Build a non-destructive index of old and new HE-100 experiment outputs."""
import csv
import json
from datetime import datetime
from pathlib import Path


ROOT = Path("/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming")
RESULTS = ROOT / "results"
SEARCH_ROOTS = (
    "weight_actually", "experiments", "stage2_readout", "full_pipeline",
    "full_resident_adaptive", "region_calibration", "results",
)
REPORT_NAMES = {
    "result.json", "selection.json", "report.json", "verification.json",
    "final_comparison.json",
}


def main():
    RESULTS.mkdir(parents=True, exist_ok=True)
    records = []
    for name in SEARCH_ROOTS:
        base = ROOT / name
        if not base.exists():
            continue
        for path in base.rglob("*.json"):
            if path.name not in REPORT_NAMES:
                continue
            stat = path.stat()
            records.append({
                "stage": name,
                "report": str(path),
                "run_directory": str(path.parent),
                "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                "bytes": stat.st_size,
            })
    records.sort(key=lambda item: item["modified_at"], reverse=True)
    payload = {
        "generated_at": datetime.now().isoformat(),
        "record_count": len(records),
        "records": records,
    }
    (RESULTS / "experiment_index.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    with (RESULTS / "experiment_index.csv").open(
            "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=("stage", "modified_at", "run_directory", "report", "bytes"))
        writer.writeheader()
        writer.writerows(records)
    print(json.dumps({"results": str(RESULTS), "record_count": len(records)}))


if __name__ == "__main__":
    main()
