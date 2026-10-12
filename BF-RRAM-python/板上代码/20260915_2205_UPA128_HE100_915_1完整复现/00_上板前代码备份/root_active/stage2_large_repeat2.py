"""Read-only second antipodal repeat for the saved large UMi calibration run."""
import json, sys
from pathlib import Path
import numpy as np
ROOT=Path("/root/He-100_Demo/Simple_MVM/boshushuxing");sys.path[:0]=[str(ROOT),"/root/He-100_Demo"]
from BF_Memristor import quantize_complex,umi_sc_channel
from He100_sdk.sdk_array_newsystem import SDKArray
BASE=ROOT/"beamforming";RUN=BASE/"stage2_readout/20260911_040014_875081_large_cal"
old=np.load(RUN/"hardware_antipodal.npy");cpu=np.load(RUN/"cpu_target.npy")
cfg=dict(h_bs=10,h_ut=1.5,d_min=10,d_max=250,sector_deg=120,l_min=1,l_max=8)
H,_=umi_sc_channel(320,128,3.5e9,cfg,np.random.default_rng(2026091404));q=quantize_complex(H,8)
Hr=q["real"].astype(np.int8);Hi=q["imag"].astype(np.int8);sdk=SDKArray(1,adc_cal_en=0)
products=[]
for x,row0 in ((Hr,0),(Hi,128),(Hr,128),(Hi,0)):
 acc=np.zeros((320,64),float)
 for start in range(0,128,8):
  for b0 in range(0,320,128):
   b1=min(b0+128,320);part=x[b0:b1,start:start+8]
   yp=np.asarray(sdk.calculate(part,addr=[row0+start,0,8,128],it_time=8,data_type=7,expand_mode=1),float)
   yn=np.asarray(sdk.calculate(-part,addr=[row0+start,0,8,128],it_time=8,data_type=7,expand_mode=1),float)
   acc[b0:b1]+=(yp[:,0::2]-yp[:,1::2]-(yn[:,0::2]-yn[:,1::2]))/2
 products.append(acc)
new=products[0]-products[1]+1j*(products[2]+products[3]);np.save(RUN/"hardware_antipodal_repeat2.npy",new)
def evaluate(hw):
 tr=slice(0,256);va=slice(256,320);est=np.zeros_like(hw[va],complex);params={}
 for name,ref,hwa in (("real",cpu.real,hw.real),("imag",cpu.imag,hw.imag)):
  d=np.column_stack((hwa[tr].ravel(),np.ones(hwa[tr].size)));s,b=np.linalg.lstsq(d,ref[tr].ravel(),rcond=None)[0]
  value=s*hwa[va]+b
  if name=="real":est.real=value
  else:est.imag=value
  params[name]={"slope":float(s),"intercept":float(b)}
 ref=cpu[va];p0,p1=np.abs(ref)**2,np.abs(est)**2
 return {"complex_nrmse":float(np.sqrt(np.mean(np.abs(est-ref)**2)/np.mean(np.abs(ref)**2))),
  "power_correlation":float(np.corrcoef(p0.ravel(),p1.ravel())[0,1]),
  "top1_code_agreement":float(np.mean(np.argmax(p0,axis=1)==np.argmax(p1,axis=1))),"calibration":params}
report={"repeat1":evaluate(old),"repeat2":evaluate(new),"average2":evaluate((old+new)/2)}
(RUN/"two_repeat_report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
