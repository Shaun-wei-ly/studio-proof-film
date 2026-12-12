# -*- coding: utf-8 -*-
"""audio_scene2.py — 第二环节（90s）配乐：弦乐/大提琴/钢琴 + 低音/铺底/轻打击递增 + 结尾 hit"""
import io, json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); STUDIO = os.path.dirname(HERE)
SC = os.path.join(STUDIO, "proof", "scene2-v0.1"); SR = 44100

def hz(m): return 440.0 * 2 ** ((m - 69) / 12.0)
def lp(x, cutoff, sr=SR):
    a = np.exp(-2*np.pi*cutoff/sr); y = np.empty_like(x); acc = 0.0
    for i in range(len(x)): acc = (1-a)*x[i] + a*acc; y[i] = acc
    return y
def env(n, at, rl, sr=SR):
    a, r = int(at*sr), int(rl*sr); e = np.ones(n)
    if a: e[:a] = np.linspace(0,1,a)
    if r: e[-r:] = np.linspace(1,0,r)
    return e
def chord(midis, dur, gain, at=0.8, rl=1.2):
    n = int(dur*SR); t = np.arange(n)/SR; y = np.zeros(n)
    for m in midis:
        for dt in (-0.12,0,0.12):
            f = hz(m)*(1+dt/100)
            y += np.sin(2*np.pi*f*t + np.random.RandomState(int(f)).rand()*0.5)
    y /= (len(midis)*3)
    return (y*env(n,at,rl)*gain).astype(np.float32)

def main():
    comp = json.load(io.open(os.path.join(SC,"scene2.json"), encoding="utf-8"))
    dur = float(comp["meta"]["duration_s"]); N = int(dur*SR)
    stems = {k: np.zeros(N, dtype=np.float32) for k in ["strings","cello","piano","sub","pad","perc","sfx"]}
    # 和声铺底（D 小调）
    prog = [([38,41,45],8),([34,38,41],8),([31,34,38],8),([33,37,40],8),
            ([38,41,45],8),([34,38,41],8),([31,34,38],8),([33,37,40],8),
            ([38,41,45],7),([38,41,46],6),([38,41,46],5)]
    pos=0.0
    for midis,d in prog:
        if pos>=dur: break
        take=min(d,dur-pos)
        c=chord(midis,take+1.0,0.15)
        i0=int(pos*SR); n=min(len(c),N-i0); stems["strings"][i0:i0+n]+=c[:n]
        pos+=d
    # 大提琴旋律
    melody=[(62,2.5),(65,2.0),(69,2.5),(67,2.0),(65,2.5),(62,2.0),(60,2.5),(58,2.5),
            (57,3.0),(62,2.5),(65,2.0),(69,2.5),(67,2.0),(70,2.5),(69,2.0),(65,2.5)]
    tc=4.0
    for m,d in melody:
        if tc>dur-2: break
        n=int(d*SR); t=np.arange(n)/SR; f=hz(m)
        y=(np.sin(2*np.pi*f*t)+0.25*np.sin(2*np.pi*2*f*t))*env(n,0.3,0.8)*(0.10+0.02*np.sin(tc))
        i0=int(tc*SR); nn=min(n,N-i0); stems["cello"][i0:i0+nn]+=y[:nn].astype(np.float32)
        tc+=d+0.5
    # 钢琴点
    for tt,m in [(0.8,74),(6,69),(12,65),(20,62),(30,67),(38.8,74),(45.2,69),(51.6,65),(58,62),(64.4,69),(72,74),(77,70),(84,62)]:
        n=int(2.0*SR); t=np.arange(n)/SR; f=hz(m)
        p=(np.sin(2*np.pi*f*t)+0.3*np.sin(2*np.pi*2*f*t))*np.exp(-5*t)*0.05
        i0=int(tt*SR); nn=min(n,N-i0); stems["piano"][i0:i0+nn]+=p[:nn].astype(np.float32)
    # 低音 / pad / 打击（按 E 与进入时间）
    anchors=comp["audio"]["energy"]; ts=np.array([a[0] for a in anchors]); es=np.array([a[1] for a in anchors])
    ecurve=np.interp(np.arange(N)/SR, ts, es)
    lay=comp["audio"]["layers"]
    tarr=np.arange(N)/SR
    # sub
    sub=np.sin(2*np.pi*55*(tarr))*np.clip((ecurve-0.45)/0.5,0,1)
    sub*= (tarr>=lay["sub"])
    stems["sub"] = (sub*0.10).astype(np.float32)
    # pad：慢和弦（D3 F3 A3）
    pad=chord([50,53,57], dur+1.0, 0.10, at=2.0, rl=3.0)
    pad_env=np.clip((ecurve-0.5)/0.5,0,1)*(tarr>=lay["pad"])
    n=min(len(pad),N); stems["pad"][:n]+= (pad[:n]*pad_env[:n]*0.9).astype(np.float32)
    # perc：每拍低频 kick
    kick=np.sin(2*np.pi*58*np.arange(int(0.18*SR))/SR)*np.exp(-16*np.arange(int(0.18*SR))/SR)
    for bt in np.arange(lay["perc"],dur,0.5):
        g=float(np.interp(bt,ts,es))-0.5
        if g<=0: continue
        i0=int(bt*SR); n=min(len(kick),N-i0); stems["perc"][i0:i0+n]+= (kick[:n]*min(0.35,g*0.9)).astype(np.float32)
    # 打字机：每个字一个 click，严格按视频的 block t0 + char_step 排
    step = float(comp["transitions"].get("char_step", 0.1333))
    r=np.random.RandomState(11).randn(int(0.014*SR)).astype(np.float32)
    click=(lp(r,7200)-lp(r,2400))*np.linspace(1,0,int(0.014*SR))**2
    click=click/(np.max(np.abs(click))+1e-9)*0.17
    for b in comp["writeBlocks"]:
        for k,ch in enumerate(b["text"]):
            ct=b["t0"]+k*step; i0=int(ct*SR); n=min(len(click),N-i0)
            if i0<N: stems["sfx"][i0:i0+n]+=click[:n]
    # 工具出现 tick
    for tl in comp["tools"]:
        n=int(0.12*SR); t=np.arange(n)/SR
        tick=(np.sin(2*np.pi*1200*t)*np.exp(-30*t))*0.12
        i0=int(tl["t0"]*SR); nn=min(n,N-i0); stems["sfx"][i0:i0+nn]+=tick[:nn].astype(np.float32)
    # 结尾 hit
    hit_t=comp["transitions"]["end_hit"]; n=int(1.6*SR); t=np.arange(n)/SR
    hit=(np.sin(2*np.pi*42*t)*np.exp(-6*t)*0.9 + lp(np.random.RandomState(5).randn(n).astype(np.float32),900)*np.exp(-9*t)*0.5)
    i0=int(hit_t*SR); nn=min(n,N-i0); stems["sfx"][i0:i0+nn]+=hit[:nn].astype(np.float32)
    # 混音
    music=stems["strings"]*1.0+stems["cello"]*0.9+stems["piano"]*0.9+stems["sub"]*1.0+stems["pad"]*0.8+stems["perc"]*0.7
    # 84–89.5：留白（音乐压到极低，近似静止），90 才爆发
    tt=np.arange(N)/SR
    quiet=(tt>=84.0)&(tt<89.6)
    music[quiet]*=0.10
    stems["sfx"][quiet]*=0.05
    mix=music+stems["sfx"]
    peak=np.max(np.abs(mix))+1e-9; mix=mix/peak*0.78
    os.makedirs(os.path.join(SC,"audio"), exist_ok=True)
    from scipy.io import wavfile
    wavfile.write(os.path.join(SC,"audio","mix.wav"),SR,(mix*32767).astype(np.int16))
    # 指标
    def rms(x): return 20*np.log10(np.sqrt(np.mean(x**2))+1e-12)
    def band(x,lo,hi):
        X=np.fft.rfft(x); f=np.fft.rfftfreq(len(x),1/SR); m=(f>=lo)&(f<hi)
        return float(np.sum(np.abs(X[m])**2)/(np.sum(np.abs(X)**2)+1e-12))
    metrics={"duration_s":dur,"mix_rms_db":round(float(rms(mix)),2),
             "music_rms_db":round(float(rms(music)),2),
             "typewriter_below_music_db":round(float(rms(stems["sfx"][int(10*SR):int(80*SR)])-rms(music[int(10*SR):int(80*SR)])),2),
             "low_band_ratio":round(band(mix[:int(84*SR)],30,220),3),
             "high_8k_ratio":round(band(mix,8000,16000),4),
             "end_hit_rms_db":round(float(rms(mix[int(hit_t*SR):int((hit_t+0.5)*SR)])),2),
             "before_hit_rms_db":round(float(rms(mix[int((hit_t-1)*SR):int(hit_t*SR)])),2)}
    json.dump(metrics, io.open(os.path.join(SC,"audio","metrics.json"),"w",encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(metrics,ensure_ascii=False,indent=2)); print("mix ->",os.path.join(SC,"audio","mix.wav"))

if __name__=="__main__": main()
