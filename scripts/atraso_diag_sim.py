# Diagnóstico com oráculos: qual informação que falta causa o atraso. Fora da amostra, um ano por vez. Não é previsão.
import json, numpy as np, pandas as pd
from scipy.optimize import nnls
from joblib import Parallel, delayed
from src.backtest import config, fase4b, folds as fl
from src.backtest.atraso import lag_hours
from src.backtest.scorecard import first_observation
from src.features import onda, table
D=pd.read_pickle("scratch/diag_nivel.pkl"); G=pd.read_pickle("scratch/diag_postos.pkl"); E=pd.read_pickle("scratch/diag_era5.pkl")
curve=fase4b.fit_rating(*fase4b.consisted_pairs()[["h","q"]].to_numpy(float).T); area=pd.read_csv(table.ZONES_CSV).set_index("zona").area_km2
grid=D.index; N=len(grid); Z=[z for z in onda.TP_H if z!="acima_foz"]
q=fase4b.discharge_of(D.h.to_numpy(float),*curve); foz=D.foz.interpolate(limit=12).ffill().bfill().to_numpy(float)
R=G[Z].where(G[Z].notna(),E[Z]).fillna(0).to_numpy(float); W=onda.bucket(R); W0=np.vstack([np.zeros((1,len(Z))),W[:-1]])
eff=R*onda.runoff_share(W0,97.0)*area[Z].to_numpy()/3.6
KR=np.array([0,6,12,18,24,30,36,48,60,72,96,120]); KF=np.array([0,6,12,18,24,30,36,42,48,60,72])
def hats(K):
    k=np.arange(K[-1]+1); return np.stack([np.interp(k,K,np.eye(len(K))[i]) for i in range(len(K))])
HR,HF=hats(KR),hats(KF)
def conv(x,h): return np.convolve(x,h)[:N]
C=[conv(foz,h) for h in HF]+[conv(eff[:,z],h) for z in range(len(Z)) for h in HR]; X=np.column_stack(C+[np.ones(N)])
F=fl.build_folds(first_observation()); lab=fl.assign(grid,F,72).to_numpy()
ok=np.isfinite(q)&(np.arange(N)>400); w=np.sqrt(1+4*(q>5000))
def fit(k):
    tr=fl.train_mask(grid,F,k)&ok; ww=np.nan_to_num(w[tr]); return nnls(X[tr]*ww[:,None],q[tr]*ww,maxiter=5000)[0]
names=[f.name for f in F]; B=dict(zip(names,Parallel(8)(delayed(fit)(k) for k in names)))
sim=np.full(N,np.nan)
for k in names: sim[lab==k]=X[lab==k]@B[k]
m=np.isfinite(sim)&np.isfinite(q); hsim=fase4b.stage_of(sim,*curve); hi=m&(D.h.to_numpy()>=600)
print(f"SIMULACAO com chuva dos postos e vazao real da Foz (sem ver a regua de Porto Maua): NSE {1-np.mean((sim[m]-q[m])**2)/np.var(q[m]):.3f}, erro na cota >=600: {np.mean(abs(hsim-D.h)[hi]):.0f} cm")
b=np.mean([B[k] for k in names],axis=0); kf=b[:len(KF)]@HF; print("tempo Foz->Porto Maua: pico do hidrograma",int(np.argmax(kf)),"h, centro",round((kf*np.arange(len(kf))).sum()/kf.sum(),1),"h, soma",round(kf.sum(),2))
for z,n in enumerate(Z):
    kr=b[len(KF)+z*len(KR):len(KF)+(z+1)*len(KR)]@HR; print(f"  {n:24s} Tp usado {onda.TP_H[n]:2d} h | medido: pico {int(np.argmax(kr)):3d} h centro {(kr*np.arange(len(kr))).sum()/max(kr.sum(),1e-9):5.1f} h peso {kr.sum():.2f}")
ev=pd.read_csv("data/processed/eventos_porto_maua.csv",parse_dates=["inicio_utc","fim_utc","hora_pico_utc"]); ev=ev[(ev.limiar_cm==720)&(ev.fim_utc<config.HOLDOUT_START)]
obs=D.h
def lags(p):
    out=[]
    for e in ev.itertuples():
        win=pd.date_range(e.inicio_utc-pd.Timedelta(hours=72),e.fim_utc+pd.Timedelta(hours=72),freq="h"); s=p.reindex(win)
        if s.notna().mean()<.7 or obs.reindex(win).notna().mean()<.7: continue
        out.append(lag_hours(s,obs))
    return out
l=lags(pd.Series(hsim,index=grid)); print("atraso da simulacao por cheia (h):",[int(x) for x in l],"mediana",np.median(l))
# cenários: o que se sabe do futuro na emissão t (dados até t-2)
def future(x,kern,L,known):
    # Σ kern[k] x(t+L-k); depois de t-2 usa o real (known) ou o último valor / zero
    out=np.zeros(N); idx=np.arange(N)
    for k in range(len(kern)):
        o=L-k; j=np.clip(idx+o,0,N-1)
        if o<=-2 or known=="real": v=x[j]
        elif known=="fica": v=x[np.clip(idx-2,0,N-1)]
        else: v=0.0
        out+=kern[k]*v
    return out
def scenario(L,fz,rn):
    f=np.full(N,np.nan); now=np.full(N,np.nan)
    for k in names:
        c=B[k]; kf=c[:len(KF)]@HF; s=future(foz,kf,L,fz)+c[-1]; n=future(foz,kf,0,"fica")+c[-1]
        for z in range(len(Z)):
            kr=c[len(KF)+z*len(KR):len(KF)+(z+1)*len(KR)]@HR
            if kr.sum()>0: s+=future(eff[:,z],kr,L,rn); n+=future(eff[:,z],kr,0,"zero")
        t=lab==k; f[t]=s[t]; now[t]=n[t]
    e0=pd.Series(q).ffill(limit=3).shift(2).to_numpy()-now; y=np.concatenate([q[L:],np.full(L,np.nan)])
    p=np.full(N,np.nan)
    for k in names:
        tr=fl.train_mask(grid,F,k)&np.isfinite(e0+y+f)&(np.nan_to_num(q)>3000); r=float((e0[tr]*(y-f)[tr]).sum()/(e0[tr]**2).sum()); t=lab==k; p[t]=(f+r*e0)[t]
    h=fase4b.stage_of(np.clip(p,50,None),*curve); yo=np.concatenate([obs.to_numpy()[L:],np.full(L,np.nan)]); h0=obs.shift(2).to_numpy(); band=np.isfinite(h+yo)&(((yo>=600)&(yo<=1000))|((h0>=600)&(h0<=1000)))
    return pd.Series(h,index=grid+pd.Timedelta(hours=L)),float(np.mean(abs(h-yo)[band]))
print("\nO QUE SE SABE DO FUTURO                          |  24 h: atraso erro |  48 h: atraso erro |  72 h: atraso erro")
tab=[("chuva dos postos E vazao da Foz","real","real"),("so a vazao da Foz (chuva futura = 0)","real","zero"),("so a chuva abaixo da Foz (Foz fica igual)","fica","real"),("nada (Foz igual, sem chuva)","fica","zero")]
res=Parallel(12)(delayed(scenario)(L,a,b) for _,a,b in tab for L in (24,48,72))
for i,(n,_,_) in enumerate(tab): print(f"{n:48s}"," ".join(f"| {np.median(lags(res[3*i+j][0])):8.0f} h {res[3*i+j][1]:5.0f} cm" for j in range(3)))
np.save("scratch/diag_B.npy",np.stack([B[k] for k in names]))
