# Diagnóstico: séries horárias até o holdout, relógio das chuvas e tamanho da chuva por cheia. Só folds.
import numpy as np, pandas as pd
from src.backtest import config, data, fase4b
from src.features import rain, table, onda
from src.qc import gauges
END=config.HOLDOUT_START
g=gauges.load_zones(causal=False); g=g[[c for c in g.columns if not str(c).startswith("n_")]]
e=rain.zone_rain("era5","precipitation"); e=e if e.index.tz else e.tz_localize("UTC")
p=rain.load_prev()[0]; p=p if p.index.tz else p.tz_localize("UTC")
grid=pd.date_range(pd.Timestamp("2018-09-01",tz="UTC"),END-pd.Timedelta(hours=1),freq="h")
G,E,P=g.reindex(grid),e.reindex(grid),p.reindex(grid)
pm=data.ana_observed("74720000").reindex(grid)
D=pd.DataFrame({"h":pm,"foz":data.ons_observed("RIUHFC").reindex(grid),"au":data.ana_observed("74500000").reindex(grid),"ita":data.ana_observed("74329000").reindex(grid),"irai":data.ana_observed("74100000").reindex(grid)})
D.to_pickle("scratch/diag_nivel.pkl"); G.to_pickle("scratch/diag_postos.pkl"); E.to_pickle("scratch/diag_era5.pkl")
print("== relogio: defasagem (h) que mais correlaciona chuva por zona. + = a segunda chega depois")
def best(a,b,ks=range(-9,10)):
    s=a.rolling(3,min_periods=3).sum(); r=[]
    for k in ks: r.append((s.corr(b.rolling(3,min_periods=3).sum().shift(-k)),k))
    return max(r)
for z in onda.TP_H:
    if z=="acima_foz": continue
    c,k=best(G[z],E[z]); c2,k2=best(G[z].loc["2024-03":],P[z].loc["2024-03":])
    d=pd.DataFrame({"g":G[z],"e":E[z]}).dropna().rolling(24).sum().iloc[::24]; big=d[d.g>=40]
    print(f"{z:24s} postos->ERA5 {k:+d} h r={c:.2f} | postos->ECMWF dia0 {k2:+d} h r={c2:.2f} | dias>=40mm: ERA5/postos mediana {(big.e/big.g).median():.2f}, ERA5<60% do posto em {(big.e<0.6*big.g).mean():.0%} (n={len(big)})")
ev=pd.read_csv("data/processed/eventos_porto_maua.csv",parse_dates=["inicio_utc","fim_utc","hora_pico_utc"]); ev=ev[(ev.limiar_cm==720)&(ev.fim_utc<END)]
area=pd.read_csv(table.ZONES_CSV).set_index("zona").area_km2.drop("acima_foz")
print("\n== por cheia: chuva nas 120 h antes do pico (mm, media abaixo da Foz), postos x ERA5; Foz: vazao 5 dias antes do pico e no maximo (m3/s)")
curve=fase4b.fit_rating(*fase4b.consisted_pairs()[["h","q"]].to_numpy(float).T); print("curva",[round(x,3) for x in curve])
for r in ev.itertuples():
    w=slice(r.hora_pico_utc-pd.Timedelta(hours=120),r.hora_pico_utc); f=lambda X:float((X.loc[w,area.index].sum()*area).sum()/area.sum())
    q=D.foz.loc[w]; qp=float(fase4b.discharge_of(np.array([r.pico_cm]),*curve)[0])
    print(f"{r.hora_pico_utc:%Y-%m-%d} pico {r.pico_cm:5.0f} cm ~{qp:6.0f} m3/s | chuva postos {f(G):4.0f} ERA5 {f(E):4.0f} | Foz inicio {q.iloc[:6].mean():6.0f} max {q.max():6.0f} ({(q.idxmax()-r.hora_pico_utc)/pd.Timedelta(hours=1):+.0f} h do pico) = {q.max()/qp:.0%} da vazao do pico")
print("\nlacunas h", D.isna().mean().round(3).to_dict())
