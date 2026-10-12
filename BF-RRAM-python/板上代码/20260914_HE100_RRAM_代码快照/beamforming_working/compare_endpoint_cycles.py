"""Read-only comparison of saved endpoint experiments; writes summary locally."""
import argparse
import json
from pathlib import Path
import numpy as np

p = argparse.ArgumentParser()
p.add_argument('baseline')
p.add_argument('candidate')
a = p.parse_args()
reports = []
for folder in [a.baseline, a.candidate]:
    root = Path(folder)
    meta = json.loads((root / '00_conditions/metadata.json').read_text())
    assert meta['status'] == 'complete'
    blocks = json.loads((root / '04_target_vs_actual/report.json').read_text())
    assert len(blocks) == 4
    result = dict(cycles=meta['cycles'], blocks=blocks, reads=[])
    for i in range(3):
        result['reads'].append({k: float(np.mean([b['reads'][i][k] for b in blocks]))
                                for k in ['cell_error_rate', 'pair_error_rate', 'normalized_mae']})
    reports.append(result)
print(json.dumps(reports, indent=2))
