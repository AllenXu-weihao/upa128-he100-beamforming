"""Read-only repeat-count analysis for the saved antipodal experiment."""
import json
from pathlib import Path
import numpy as np

root = Path("/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming/stage2_readout")
source = root / "20260911_035651_263930_antipodal"
reference_run = root / "20260911_035227_307656_complex64"
target = np.load(reference_run / "cpu_target.npy")
readback = np.load(reference_run / "cpu_readback_weight.npy")
hardware = [np.load(source / ("hardware_antipodal_repeat%d.npy" % i)) for i in (1,2,3)]


def metrics(reference, hw):
    tr, va = slice(0,32), slice(32,64)
    estimate = np.zeros_like(hw[va], dtype=complex)
    for ref_axis, hw_axis, name in ((reference.real, hw.real, "real"),
                                    (reference.imag, hw.imag, "imag")):
        design = np.column_stack((hw_axis[tr].ravel(), np.ones(hw_axis[tr].size)))
        slope, intercept = np.linalg.lstsq(design, ref_axis[tr].ravel(), rcond=None)[0]
        value = slope * hw_axis[va] + intercept
        if name == "real": estimate.real = value
        else: estimate.imag = value
    ref = reference[va]
    nrmse = float(np.sqrt(np.mean(np.abs(estimate-ref)**2)/np.mean(np.abs(ref)**2)))
    p0, p1 = np.abs(ref)**2, np.abs(estimate)**2
    return {"complex_nrmse": nrmse,
            "power_correlation": float(np.corrcoef(p0.ravel(),p1.ravel())[0,1]),
            "top1_code_agreement": float(np.mean(np.argmax(p0,axis=1)==np.argmax(p1,axis=1)))}


report = []
for count in (1,2,3):
    hw = np.mean(hardware[:count], axis=0)
    report.append({"averaged_repeats": count,
                   "to_target": metrics(target, hw),
                   "to_readback": metrics(readback, hw)})
(source / "repeat_count_report.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
