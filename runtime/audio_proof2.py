# -*- coding: utf-8 -*-
"""audio_proof2.py — 证明段 v0.2：音乐 + 切镜 whoosh + 文字 tick + 光束 shimmer + 双爆点"""
import io, json, os
import numpy as np

HERE=os.path.dirname(os.path.abspath(__file__)); STUDIO=os.path.dirname(HERE)
SEG=os.path.join(STUDIO,"proof","segment3-v0.2"); SR=44100

def hz(m): return 440.0*2**((m-69)/12.0)
def lp(x,cut,sr=SR):
    a=np.exp(-2*np.pi*cut/sr); y=np.empty_like(x); acc=0.0
    for i in range(len(x)): acc=(1-a)*x[i]+a*acc; y[i]=acc
    return y
def env(n,at,rl,sr=SR):
    a,r=int(at*sr),int(rl*sr); e=np.ones(n)
    if a: e[:a]=np.linspace(0,1,a)
    if r: e[-r:]=np.linspace(1,0,r)
    return e
def chord(mids,dur,gain,at=1.2,rl=1.5):
    n=int(dur*SR); t=np.arange(n)/SR; y=np.zeros(n)
    for m in mids:
        for dt in (-0.12,0,0.12):
            f=hz(m)*(1+dt/100); y+=np.sin(2*np.pi*f*t+np.random.RandomState(int(f)).rand()*0.5)
    return ((y/(len(mids)*3))*env(n,at,rl)*gain).astype(np.float32)

def main():
    comp=json.load(io.open(os.path.join(SEG,"proof.json"),encoding="utf-8"))
    dur=float(comp["meta"]["duration_s"]); N=int(dur*SR)
    st={k:np.zeros(N,dtype=np.float32) for k in ["strings","cello","piano","sub","pad","perc","sfx"]}
    # 和声铺底
    prog=[([38,41,45],8),([34,38,41],8),([31,34,38],8),([33,37,40],8)]
    pos=0.0;i=0
    while pos<dur:
        mids,d=prog[i%4]; take=min(d,dur-pos)
        c=chord(mids,take+1.0,0.20)
        i0=int(pos*SR); n=min(len(c),N-i0); st["strings"][i0:i0+n]+=c[:n]
        pos+=d;i+=1
    # 大提琴旋律
    mel=[(62,3),(65,2.5),(69,3),(67,2.5),(65,2.5),(62,3),(60,2.5),(58,3),(57,3.5),
         (62,2.5),(65,2.5),(69,3),(67,2.5),(70,2.5),(69,3),(65,3),(62,3.5)]
    tc=8.0
    for m,d in mel:
        if tc>225: break
        n=int(d*SR);t=np.arange(n)/SR;f=hz(m)
        y=(np.sin(2*np.pi*f*t)+0.25*np.sin(4*np.pi*f*t))*env(n,0.4,0.9)*(0.13+0.03*np.sin(tc))
        i0=int(tc*SR);nn=min(n,N-i0); st["cello"][i0:i0+nn]+=y[:nn].astype(np.float32)
        tc+=d+0.7
    # 能量与分层
    anchors=comp["audio"]["energy"]; ts=np.array([a[0] for a in anchors]);es=np.array([a[1] for a in anchors])
    tarr=np.arange(N)/SR; ecurve=np.interp(tarr,ts,es); lay=comp["audio"]["layers"]
    sub=np.sin(2*np.pi*55*tarr)*np.clip((ecurve-0.42)/0.5,0,1)*(tarr>=lay["sub"])
    st["sub"]=(sub*0.15).astype(np.float32)
    pad=chord([50,53,57],dur+1,0.12,at=2,rl=3); pe=np.clip((ecurve-0.5)/0.5,0,1)*(tarr>=lay["pad"])
    nn=min(len(pad),N); st["pad"][:nn]+=(pad[:nn]*pe[:nn]*0.9).astype(np.float32)
    # 节奏：kick + hat（120 BPM，股市般的驱动感）
    kick=np.sin(2*np.pi*58*np.arange(int(0.18*SR))/SR)*np.exp(-16*np.arange(int(0.18*SR))/SR)
    hat=lp(np.random.RandomState(4).randn(int(0.04*SR)).astype(np.float32),9000)*np.linspace(1,0,int(0.04*SR))**2
    for bt in np.arange(lay["perc"],dur,0.5):
        e=float(np.interp(bt,ts,es)); g=e-0.5
        if g<=0: continue
        i0=int(bt*SR); n=min(len(kick),N-i0); st["perc"][i0:i0+n]+=(kick[:n]*min(0.34,g*0.9)).astype(np.float32)
        if e>0.62:
            for off in (0.25,):
                j0=int((bt+off)*SR); n2=min(len(hat),N-j0)
                if j0<N: st["perc"][j0:j0+n2]+=(hat[:n2]*0.10).astype(np.float32)
    # 切镜 whoosh
    for ct in comp["audio"]["cuts"]:
        n=int(0.30*SR); t=np.arange(n)/SR
        w=lp(np.random.RandomState(int(ct*7)).randn(n).astype(np.float32),1800+int(2000*0.5))
        w=w*np.sin(np.pi*np.clip(t/0.30,0,1))**2*0.10
        i0=int((ct-0.08)*SR); nn=min(n,N-i0)
        if i0>=0: st["sfx"][i0:i0+nn]+=w[:nn].astype(np.float32)
    # 文字出现 tick
    tick=lp(np.random.RandomState(9).randn(int(0.03*SR)).astype(np.float32),7000)*np.linspace(1,0,int(0.03*SR))**2
    tick=tick/(np.max(np.abs(tick))+1e-9)*0.05
    for shot in comp["shots"]:
        for ln in shot.get("lines",[]):
            i0=int(ln["t0"]*SR); n=min(len(tick),N-i0)
            if i0<N: st["sfx"][i0:i0+n]+=tick[:n]
    # 光束 shimmer
    for shot in comp["shots"]:
        for bm in shot.get("beams",[]):
            n=int(0.5*SR); t=np.arange(n)/SR
            f0=2600; f1=1200
            ph=2*np.pi*(f0*t+0.5*(f1-f0)/0.5*t**2)
            s=np.sin(ph)*np.exp(-4*t)*0.035
            i0=int(bm["t0"]*SR); nn=min(n,N-i0)
            if i0<N: st["sfx"][i0:i0+nn]+=s[:nn].astype(np.float32)
    # 爆点：drop + hit
    for pk in comp["peaks"]:
        tp=pk["t"]; m=(tarr>=tp-pk["pre"])&(tarr<tp)
        for k in ["strings","cello","piano","sub","pad","perc"]: st[k][m]*=0.04
        n=int(2.2*SR); t=np.arange(n)/SR
        hit=(np.sin(2*np.pi*42*t)*np.exp(-5*t)*1.1 + lp(np.random.RandomState(3).randn(n).astype(np.float32),900)*np.exp(-8*t)*0.7)
        i0=int(tp*SR); nn=min(n,N-i0); st["sfx"][i0:i0+nn]+=hit[:nn].astype(np.float32)
    # 混音
    music=st["strings"]*1.0+st["cello"]*0.9+st["piano"]*0.8+st["sub"]*1.0+st["pad"]*0.8+st["perc"]*0.8
    mix=music+st["sfx"]
    peak=np.max(np.abs(mix))+1e-9; mix=mix/peak*0.80
    os.makedirs(os.path.join(SEG,"audio"),exist_ok=True)
    from scipy.io import wavfile
    wavfile.write(os.path.join(SEG,"audio","mix.wav"),SR,(mix*32767).astype(np.int16))
    def rms(x): return 20*np.log10(np.sqrt(np.mean(x**2))+1e-12)
    metrics={"duration_s":dur,"mix_rms_db":round(float(rms(mix)),2),
             "drop1_db":round(float(rms(mix[int((150-0.7)*SR):int(149.9*SR)])),2),
             "peak1_db":round(float(rms(mix[int(150*SR):int(150.8*SR)])),2),
             "drop2_db":round(float(rms(mix[int((205-0.7)*SR):int(204.9*SR)])),2),
             "peak2_db":round(float(rms(mix[int(205*SR):int(205.8*SR)])),2),
             "sections":{k:round(float(rms(mix[int(a*SR):int(b*SR)])),2) for k,a,b in
                         [("P1",8,55),("P2",55,95),("P3",95,160),("P4",160,215),("P5",215,240)]}}
    json.dump(metrics,io.open(os.path.join(SEG,"audio","metrics.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=2)
    print(json.dumps(metrics,ensure_ascii=False,indent=2)); print("mix ->",os.path.join(SEG,"audio","mix.wav"))

if __name__=="__main__": main()
