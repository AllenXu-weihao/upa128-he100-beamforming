"""Read-only random-probe calibration, independently validated on saved UMi data."""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
import numpy as np

sys.path.insert(0,"/root/He-100_Demo")
from He100_sdk.sdk_array_newsystem import SDKArray

BASE=Path("/root/He-100_Demo/Simple_MVM/boshushuxing/beamforming")
WEIGHTS=BASE/"weight_actually/20260910_101825_882097_chip1_endpoint_Nt128_Nc128_W2_c480"
VALID=BASE/"stage2_readout/20260911_035227_307656_complex64"
OUT=BASE/"stage2_readout"/(datetime.now().strftime("%Y%m%d_%H%M%S_%f")+"_random_cal")
OUT.mkdir(parents=True,exist_ok=False);shutil.copy2(__file__,OUT/"script.py")
sdk=SDKArray(1,adc_cal_en=0);rng=np.random.RandomState(2026091405)
meta={"status":"started","calibration_vectors":256,"calibration_input":"uniform int8 [-127,127]",
      "validation":"independent saved UMi 64 users","seg_h":8,"it_time":8,"antipodal":True,
      "repeats":1,"batch":128,"no_weight_write":True}
(OUT/"metadata.json").write_text(json.dumps(meta,indent=2));print("OUTPUT_DIR="+str(OUT),flush=True)

def hardware(x,row0):
    acc=np.zeros((len(x),64),float)
    for start in range(0,128,8):
        for b0 in range(0,len(x),128):
            b1=min(b0+128,len(x));part=x[b0:b1,start:start+8]
            yp=np.asarray(sdk.calculate(part,addr=[row0+start,0,8,128],it_time=8,data_type=7,expand_mode=1),float)
            yn=np.asarray(sdk.calculate(-part,addr=[row0+start,0,8,128],it_time=8,data_type=7,expand_mode=1),float)
            acc[b0:b1]+=(yp[:,0::2]-yp[:,1::2]-(yn[:,0::2]-yn[:,1::2]))/2
    return acc

probe=rng.randint(-127,128,size=(256,128)).astype(np.int8)
np.save(OUT/"calibration_input.npy",probe)
cal={}
for role,row0 in (("Fr",0),("Fi",128)):
    w=np.load(WEIGHTS/("01_target_set/%s_codes64_127_ternary.npy"%role)).astype(float)
    gold=probe.astype(float)@w;hw=hardware(probe,row0)
    slopes=[];intercepts=[]
    for c in range(64):
        d=np.column_stack((hw[:,c],np.ones(len(hw))));s,b=np.linalg.lstsq(d,gold[:,c],rcond=None)[0]
        slopes.append(float(s));intercepts.append(float(b))
    cal[role]={"slope":slopes,"intercept":intercepts,
               "calibration_nrmse":float(np.sqrt(np.mean((hw*np.asarray(slopes)+np.asarray(intercepts)-gold)**2)/np.mean(gold**2)))}
    np.save(OUT/(role+"_probe_hardware.npy"),hw)
(OUT/"calibration.json").write_text(json.dumps(cal,indent=2))

Hr=np.load(VALID/"Hr_int8.npy").astype(np.int8);Hi=np.load(VALID/"Hi_int8.npy").astype(np.int8)
cpu=np.load(VALID/"cpu_target.npy")
hrfr=hardware(Hr,0);hifi=hardware(Hi,128);hrfi=hardware(Hr,128);hifr=hardware(Hi,0)

def apply(y,role,per_col):
    if per_col:return y*np.asarray(cal[role]["slope"])+np.asarray(cal[role]["intercept"])
    # Fit one stable scalar from all random-probe samples for comparison.
    w=np.load(WEIGHTS/("01_target_set/%s_codes64_127_ternary.npy"%role)).astype(float)
    gold=probe.astype(float)@w;hw=np.load(OUT/(role+"_probe_hardware.npy"))
    d=np.column_stack((hw.ravel(),np.ones(hw.size)));s,b=np.linalg.lstsq(d,gold.ravel(),rcond=None)[0]
    return y*s+b

def metrics(est):
    nrmse=float(np.sqrt(np.mean(np.abs(est-cpu)**2)/np.mean(np.abs(cpu)**2)))
    p0,p1=np.abs(cpu)**2,np.abs(est)**2
    return {"complex_nrmse":nrmse,"power_correlation":float(np.corrcoef(p0.ravel(),p1.ravel())[0,1]),
            "top1_code_agreement":float(np.mean(np.argmax(p0,axis=1)==np.argmax(p1,axis=1)))}
report={}
for name,per_col in (("random_probe_global",False),("random_probe_per_codeword",True)):
    est=apply(hrfr,"Fr",per_col)-apply(hifi,"Fi",per_col)+1j*(apply(hrfi,"Fi",per_col)+apply(hifr,"Fr",per_col))
    report[name]=metrics(est);np.save(OUT/(name+"_estimate.npy"),est)
(OUT/"report.json").write_text(json.dumps(report,indent=2));meta["status"]="complete"
(OUT/"metadata.json").write_text(json.dumps(meta,indent=2));print(json.dumps(report,indent=2),flush=True)
