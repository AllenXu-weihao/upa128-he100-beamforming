"""Stage 1 only: ternary codebook endpoint pair programming, no MVM."""
import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
import numpy as np
from program_verify_codebook import make_dft_codebook, save_matrix


def encode(q):
    assert np.isin(q, [-1, 0, 1]).all()
    out = np.full((q.shape[0], q.shape[1] * 2), -8, dtype=np.int8)
    out[:, 0::2] = np.where(q == 1, 7, -8)
    out[:, 1::2] = np.where(q == -1, 7, -8)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--execute', action='store_true')
    p.add_argument('--cycles', type=int, default=240)
    p.add_argument('--output-root', required=True)
    a = p.parse_args()
    assert 1 <= a.cycles <= 480
    fr, fi, scale, _ = make_dft_codebook(128, 128, 2)
    blocks = []
    # Reuse the established 256-row beamforming footprint in two batches.
    # All four tiles are archived; the final resident state is the second half.
    for half in range(2):
        for name, q, row in [('Fr', fr, 0), ('Fi', fi, 128)]:
            tile = q[:, half * 64:(half + 1) * 64]
            target = encode(tile)
            assert np.array_equal(target[:, ::2].astype(int) - target[:, 1::2], tile * 15)
            blocks.append((name + '_codes%d_%d' % (half * 64, half * 64 + 63),
                           [row, 0, 128, 128], tile, target))
    if not a.execute:
        print('Mapping self-test PASS; 4 tiles, chip1 rows0:256 cols0:128, cycles', a.cycles)
        return
    out = Path(a.output_root) / (datetime.now().strftime('%Y%m%d_%H%M%S_%f') +
                               '_chip1_endpoint_Nt128_Nc128_W2_c%d' % a.cycles)
    out.mkdir(parents=True, exist_ok=False)
    print('OUTPUT_DIR=' + str(out), flush=True)
    for folder in ['00_conditions', '01_target_set', '02_before_write', '03_actual_readback', '04_target_vs_actual']:
        (out / folder).mkdir()
    for source in [Path(__file__), Path(__file__).with_name('program_verify_codebook.py')]:
        shutil.copy2(str(source), str(out / '00_conditions' / source.name))
    meta = dict(status='started', chip_id=1, cycles=a.cycles, repeats=3,
                board_time=datetime.now().isoformat(), scale=scale,
                mapping='q -> (+7,-8) / (-8,-8) / (-8,+7); difference /15',
                layout='Two batches reuse rows0:256; final resident codewords64:128 only',
                comparison='raw readback, no rounding to ternary; median is not majority voting',
                script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    def write_meta():
        (out / '00_conditions' / 'metadata.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
    write_meta()
    from He100_sdk.sdk_array_newsystem import SDKArray
    sdk = SDKArray(1, adc_cal_en=0)
    reports = []
    for name, addr, q, target in blocks:
        print('Programming ' + name, flush=True)
        save_matrix(out / '01_target_set', name + '_ternary', q)
        save_matrix(out / '01_target_set', name + '_sdk_endpoint', target)
        before = np.asarray(sdk.get_weight_int4(addr=addr, acc_times=1, verbose=0))
        save_matrix(out / '02_before_write', name, before)
        sdk.set_weight_int4(weight=target, addr=addr, prog_cycle=a.cycles, verbose=0)
        reads = []
        metrics = []
        for i in range(3):
            read = np.asarray(sdk.get_weight_int4(addr=addr, acc_times=1, verbose=0), dtype=np.int16)
            assert read.shape == target.shape
            reads.append(read)
            save_matrix(out / '03_actual_readback', name + '_read%02d' % (i + 1), read)
            diff = read[:, ::2] - read[:, 1::2]
            error = diff - q.astype(np.int16) * 15
            metrics.append(dict(cell_error_rate=float(np.mean(read != target)),
                                pair_error_rate=float(np.mean(error != 0)),
                                normalized_mae=float(np.mean(np.abs(error)) / 15)))
            rows, cols = np.indices(q.shape)
            data = np.column_stack([rows.ravel(), cols.ravel(), q.ravel(),
                                    read[:, ::2].ravel(), read[:, 1::2].ravel(),
                                    diff.ravel(), (diff / 15.0).ravel(), (error / 15.0).ravel()])
            np.savetxt(out / '04_target_vs_actual' / (name + '_read%02d.csv' % (i + 1)),
                       data, delimiter=',', fmt='%.9g', comments='',
                       header='row,local_codeword,target_ternary,read_pos,read_neg,difference,actual_normalized,error_normalized')
        # Preserve a median explicitly; never label it a majority vote.
        save_matrix(out / '03_actual_readback', name + '_median', np.median(reads, axis=0))
        reports.append(dict(tile=name, addr=addr, reads=metrics))
        (out / '04_target_vs_actual' / 'report.json').write_text(json.dumps(reports, indent=2), encoding='utf-8')
        print(json.dumps(reports[-1]), flush=True)
    meta['status'] = 'complete'
    meta['first_read_pair_error_rate'] = float(np.mean([r['reads'][0]['pair_error_rate'] for r in reports]))
    meta['first_read_normalized_mae'] = float(np.mean([r['reads'][0]['normalized_mae'] for r in reports]))
    write_meta()
    print(json.dumps(meta), flush=True)


if __name__ == '__main__':
    main()
