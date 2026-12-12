# -*- coding: utf-8 -*-
"""audio_proof.py — 证明段（240s）配乐：弦乐/大提琴/钢琴 → sub/pad/perc；双爆点 drop+hit"""
import io, json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); STUDIO = os.path.dirname(HERE)
SEG = os.path.join(STUDIO, "proof", "segment3-v0.1"); SR = 44100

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
def chord(mids,dur,gain,at=1.2,rl=1.6):
    n=int(dur*SR); t=np.arange(n)/SR; y=np.zeros(n)
    for m in mids:
        for dt in (-0.12,0,0.12):
            f=hz(m)*(1+dt/100)
            y+=np.sin(2*np.pi*f*t+np.random.RandomState(int(f)).rand()*0.5)
    y/= (len(mids)*3)
    return (y*env(n,at,rl)*gain).astype(np.float32)

def main():
    comp=json.load(io.open(os.path.join(SEG,"proof.json"),encoding="utf-8"))
    dur=float(comp["meta"]["duration_s"]); N=int(dur*SR)
    st={k:np.zeros(N,dtype=np.float32) for k in ["strings","cello","piano","sub","pad","perc","sfx"]}
    # 和声（D 小调，8s 一段）
    prog=[([38,41,45],8),([34,38,41],8),([31,34,38],8),([33,37,40],8)]
    pos=0.0; i=0
    while pos<dur:
        mids,d=prog[i%4]
        take=min(d,dur-pos)
        c=chord(mids,take+1.2,0.24)
        i0=int(pos*SR); n=min(len(c),N-i0); st["strings"][i0:i0+n]+=c[:n]
        pos+=d; i+=1
    # 大提琴
    mel=[(62,3),(65,2.5),(69,3),(67,2.5),(65,2.5),(62,3),(60,2.5),(58,3),(57,3.5),
         (62,2.5),(65,2.5),(69,3),(67,2.5),(70,2.5),(69,3),(65,3),(62,3.5),(58,3),(57,4)]
    tc=8.0
    for m,d in mel:
        if tc>225: break
        n=int(d*SR); t=np.arange(n)/SR; f=hz(m)
        y=(np.sin(2*np.pi*f*t)+0.25*np.sin(4*np.pi*f*t))*env(n,0.4,1.0)*(0.15+0.03*np.sin(tc))
        i0=int(tc*SR); nn=min(n,N-i0); st["cello"][i0:i0+nn]+=y[:nn].astype(np.float32)
        tc+=d+0.7
    # 钢琴点：文字出现时
    for tx in comp["texts"]:
        tt=tx["t0"]; m=[74,69,65,62,67,70][int(tt)%6]
        n=int(2.2*SR); t=np.arange(n)/SR; f=hz(m)
        p=(np.sin(2*np.pi*f*t)+0.3*np.sin(4*np.pi*f*t))*np.exp(-5*t)*0.045
        i0=int(tt*SR); nn=min(n,N-i0); st["piano"][i0:i0+nn]+=p[:nn].astype(np.float32)
    # 能量/分层
    anchors=comp["audio"]["energy"]; ts=np.array([a[0] for a in anchors]); es=np.array([a[1] for a in anchors])
    tarr=np.arange(N)/SR; ecurve=np.interp(tarr,ts,es)
    lay=comp["audio"]["layers"]
    sub=np.sin(2*np.pi*55*tarr)*np.clip((ecurve-0.45)/0.5,0,1)*(tarr>=lay["sub"])
    st["sub"]=(sub*0.16).astype(np.float32)
    pad=chord([50,53,57],dur+1,0.15,at=2,rl=3)
    pe=np.clip((ecurve-0.5)/0.5,0,1)*(tarr>=lay["pad"])
    nn=min(len(pad),N); st["pad"][:nn]+=(pad[:nn]*pe[:nn]*0.9).astype(np.float32)
    kick=np.sin(2*np.pi*58*np.arange(int(0.18*SR))/SR)*np.exp(-16*np.arange(int(0.18*SR))/SR)
    for bt in np.arange(lay["perc"],dur,0.5):
        g=float(np.interp(bt,ts,es))-0.55
        if g<=0: continue
        i0=int(bt*SR); n=min(len(kick),N-i0); st["perc"][i0:i0+n]+=(kick[:n]*min(0.30,g*0.8)).astype(np.float32)
    # 文字出现轻点
    tick=lp(np.random.RandomState(9).randn(int(0.03*SR)).astype(np.float32),6000)*np.linspace(1,0,int(0.03*SR))**2
    tick=tick/(np.max(np.abs(tick))+1e-9)*0.05
    for tx in comp["texts"]:
        i0=int(tx["t0"]*SR); n=min(len(tick),N-i0)
        st["sfx"][i0:i0+n]+=tick[:n]
    # 爆点：前 0.8s drop（音乐近乎静音），hit 冲击
    for pk in comp["peaks"]:
        tp=pk["t"]
        m1=(tarr>=tp-pk["pre"])&(tarr<tp)
        st["strings"][m1]*=0.05; st["cello"][m1]*=0.05; st["piano"][m1]*=0.05
        st["sub"][m1]*=0.05; st["pad"][m1]*=0.05; st["perc"][m1]*=0.05
        n=int(2.0*SR); t=np.arange(n)/SR
        hit=(np.sin(2*np.pi*44*t)*np.exp(-5*t)*1.0 + lp(np.random.RandomState(3).randn(n).astype(np.float32),800)*np.exp(-8*t)*0.6)
        i0=int(tp*SR); nn=min(n,N-i0); st["sfx"][i0:i0+nn]+=hit[:nn].astype(np.float32)
    # 混音
    music=st["strings"]*1.0+st["cello"]*0.9+st["piano"]*0.9+st["sub"]*1.0+st["pad"]*0.8+st["perc"]*0.7
    mix=music+st["sfx"]
    # 自动音量包络弱化（避免长段过响）
    mix=mix*0.9
    peak=np.max(np.abs(mix))+1e-9; mix=mix/peak*0.75
    os.makedirs(os.path.join(SEG,"audio"),exist_ok=True)
    from scipy.io import wavfile
    wavfile.write(os.path.join(SEG,"audio","mix.wav"),SR,(mix*32767).astype(np.int16))
    def rms(x): return 20*np.log10(np.sqrt(np.mean(x**2))+1e-12)
    def sec(a,b): return float(rms(mix[int(a*SR):int(b*SR)]))
    metrics={"duration_s":dur,"mix_rms_db":round(float(rms(mix)),2),
             "drop1_db":round(float(rms(mix[int((150-0.7)*SR):int(149.9*SR)])),2),
             "peak1_db":round(float(rms(mix[int(150*SR):int(150.8*SR)])),2),
             "drop2_db":round(float(rms(mix[int((205-0.7)*SR):int(204.9*SR)])),2),
             "peak2_db":round(float(rms(mix[int(205*SR):int(205.8*SR)])),2),
             "sections":{k:round(sec(a,b),2) for k,a,b in
                         [("P1",8,55),("P2",55,95),("P3",95,160),("P4",160,215),("P5",215,240)]}}
    json.dump(metrics,io.open(os.path.join(SEG,"audio","metrics.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=2)
    print(json.dumps(metrics,ensure_ascii=False,indent=2)); print("mix ->",os.path.join(SEG,"audio","mix.wav"))

if __name__=="__main__": main()
