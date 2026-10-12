"""Read-only large-sample calibration of antipodal complex HF."""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
import numpy as np

ROOT = Path("/root/He-100_Demo/Simple_MVM/boshushuxing")
sys.path[:0] = [str(ROOT), "/root/He-100_Demo"]
from BF_Memristor import quantize_complex, umi_sc_channel
from He100_sdk.sdk_array_newsystem import SDKArray

BASE = ROOT / "beamforming"
WEIGHTS = BASE / "weight_actually/20260910_101825_882097_chip1_endpoint_Nt128_Nc128_W2_c480"
OUT = BASE / "stage2_readout" / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_large_cal")
OUT.mkdir(parents=True, exist_ok=False)
shutil.copy2(__file__, OUT / "script.py")
meta = {"status":"started","train":256,"validation":64,"users":320,"batch":128,
        "seg_h":8,"it_time":8,"antipodal":True,"repeats":1,"channel_seed":2026091404,
        "no_weight_write":True,"weight_source":str(WEIGHTS)}
(OUT/"metadata.json").write_text(json.dumps(meta,indent=2))
print("OUTPUT_DIR="+str(OUT),flush=True)

cfg=dict(h_bs=10,h_ut=1.5,d_min=10,d_max=250,sector_deg=120,l_min=1,l_max=8)
H,_=umi_sc_channel(320,128,3.5e9,cfg,np.random.default_rng(meta["channel_seed"]))
Hq=quantize_complex(H,8); Hr=Hq["real"].astype(np.int8); Hi=Hq["imag"].astype(np.int8)
Fr=np.load(WEIGHTS/"01_target_set/Fr_codes64_127_ternary.npy").astype(float)
Fi=np.load(WEIGHTS/"01_target_set/Fi_codes64_127_ternary.npy").astype(float)
cpu=Hr.astype(float)@Fr-Hi.astype(float)@Fi+1j*(Hr.astype(float)@Fi+Hi.astype(float)@Fr)
sdk=SDKArray(1,adc_cal_en=0)
products=[]
for x,row0 in ((Hr,0),(Hi,128),(Hr,128),(Hi,0)):
    acc=np.zeros((320,64),float)
    for start in range(0,128,8):
        for batch0 in range(0,320,128):
            batch1=min(batch0+128,320); part=x[batch0:batch1,start:start+8]
            yp=np.asarray(sdk.calculate(part,addr=[row0+start,0,8,128],it_time=8,data_type=7,expand_mode=1),float)
            yn=np.asarray(sdk.calculate(-part,addr=[row0+start,0,8,128],it_time=8,data_type=7,expand_mode=1),float)
            acc[batch0:batch1]+=(yp[:,0::2]-yp[:,1::2]-(yn[:,0::2]-yn[:,1::2]))/2
    products.append(acc)
hw=products[0]-products[1]+1j*(products[2]+products[3])
np.save(OUT/"cpu_target.npy",cpu);np.save(OUT/"hardware_antipodal.npy",hw)

def evaluate(per_column):
    tr=slice(0,256);va=slice(256,320);est=np.zeros_like(hw[va],complex);params={}
    for name,ref,hwa in (("real",cpu.real,hw.real),("imag",cpu.imag,hw.imag)):
        if per_column:
            slopes=[];intercepts=[];value=np.zeros_like(hwa[va])
            for c in range(64):
                d=np.column_stack((hwa[tr,c],np.ones(256)));s,b=np.linalg.lstsq(d,ref[tr,c],rcond=None)[0]
                value[:,c]=s*hwa[va,c]+b;slopes.append(float(s));intercepts.append(float(b))
        else:
            d=np.column_stack((hwa[tr].ravel(),np.ones(hwa[tr].size)));s,b=np.linalg.lstsq(d,ref[tr].ravel(),rcond=None)[0]
            value=s*hwa[va]+b;slopes=[float(s)];intercepts=[float(b)]
        if name=="real":est.real=value
        else:est.imag=value
        params[name]={"slope":slopes,"intercept":intercepts}
    ref=cpu[va];nrmse=float(np.sqrt(np.mean(np.abs(est-ref)**2)/np.mean(np.abs(ref)**2)))
    p0,p1=np.abs(ref)**2,np.abs(est)**2
    return {"complex_nrmse":nrmse,"power_correlation":float(np.corrcoef(p0.ravel(),p1.ravel())[0,1]),
            "top1_code_agreement":float(np.mean(np.argmax(p0,axis=1)==np.argmax(p1,axis=1))),"parameters":params}
report={"global":evaluate(False),"per_codeword":evaluate(True)}
(OUT/"report.json").write_text(json.dumps(report,indent=2));meta["status"]="complete"
(OUT/"metadata.json").write_text(json.dumps(meta,indent=2));print(json.dumps(report,indent=2),flush=True)
