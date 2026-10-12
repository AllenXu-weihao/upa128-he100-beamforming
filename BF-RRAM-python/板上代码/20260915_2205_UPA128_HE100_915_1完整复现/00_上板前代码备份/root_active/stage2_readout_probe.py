"""Stage2 read-only MVM pilot on resident codewords64:127; never programs."""
import json
import sys
import shutil
from pathlib import Path
from datetime import datetime
import numpy as np
sys.path.insert(0, '/root/He-100_Demo')
from He100_sdk.sdk_array_newsystem import SDKArray

base = Path('/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming')
source = base / 'weight_actually/20260910_101825_882097_chip1_endpoint_Nt128_Nc128_W2_c480'
out = base / 'stage2_readout' / datetime.now().strftime('%Y%m%d_%H%M%S_%f')
out.mkdir(parents=True)
shutil.copy2(__file__, out / 'script.py')
meta = dict(status='started', source=str(source), chip=1, data_type=7,
            expand_mode=1, ret_mode=0, adc_cal_en=0,
            note='SDK accumulated digital output, not amperes or raw per-bit ADC samples; no programming')
def dump():
    (out / 'metadata.json').write_text(json.dumps(meta, indent=2))
dump()
print('OUTPUT_DIR=' + str(out), flush=True)
sdk = SDKArray(1, adc_cal_en=0)
reports = []
for name, offset in [('Fr', 0), ('Fi', 128)]:
    q = np.load(source / ('01_target_set/' + name + '_codes64_127_ternary.npy')).astype(np.int64)
    before = np.asarray(sdk.get_weight_int4(addr=[offset,0,128,128], verbose=0))
    np.save(out / (name + '_weight_before.npy'), before)
    for height in [1, 4, 8]:
        # Start at row1: row0 of Fi is identically zero.
        target = q[1:1+height, :8]
        vectors = [np.zeros(height, dtype=np.int8)]
        for amp in [1, 8, 32, 64, 127, -1, -8, -32, -64, -128]:
            v = np.zeros(height, dtype=np.int8)
            v[0] = amp
            vectors.append(v)
            vectors.append(np.full(height, amp, dtype=np.int8))
        x = np.stack(vectors)
        gold = x.astype(np.int64) @ target
        for it in [1, 5, 10]:
            tag = '%s_h%d_it%d' % (name, height, it)
            folder = out / tag
            folder.mkdir()
            np.savetxt(folder / 'input.csv', x, fmt='%d', delimiter=',')
            np.savetxt(folder / 'cpu_target.csv', gold, fmt='%d', delimiter=',')
            np.save(folder / 'target_weights.npy', target)
            values = []
            for repeat in range(3):
                y = np.asarray(sdk.calculate(x, addr=[offset+1,0,height,16],
                     it_time=it, data_type=7, expand_mode=1, ret_mode=0)).astype(np.int64)
                assert y.shape == (len(x),16)
                diff = y[:,::2] - y[:,1::2]
                np.save(folder / ('sdk_columns_%d.npy' % repeat), y)
                np.savetxt(folder / ('sdk_columns_%d.csv' % repeat), y, fmt='%d', delimiter=',')
                np.savetxt(folder / ('difference_%d.csv' % repeat), diff, fmt='%d', delimiter=',')
                values.append(diff)
            observed = np.mean(values, axis=0)
            # Gain is descriptive fit only, not calibrated validation accuracy.
            design = np.column_stack([gold.ravel(), np.ones(gold.size)])
            gain, bias = np.linalg.lstsq(design, observed.ravel(), rcond=None)[0]
            residual = observed - (gain * gold + bias)
            report = dict(case=tag, gain=float(gain), bias=float(bias),
                fit_residual_rmse=float(np.sqrt(np.mean(residual**2))),
                zero_input_max=float(np.max(np.abs(observed[0]))),
                repeat_std=float(np.mean(np.std(values, axis=0))),
                sdk_diff_min=int(np.min(values)), sdk_diff_max=int(np.max(values)))
            reports.append(report)
            (out / 'report.json').write_text(json.dumps(reports, indent=2))
            print(json.dumps(report), flush=True)
meta['status'] = 'complete'
meta['cases'] = len(reports)
dump()
