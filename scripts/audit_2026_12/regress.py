"""Regressão simples, deixa-uma-cheia-de-fora, usando só o que se sabe na emissão (+ chuva futura perfeita como teto)."""
import runpy, math
import numpy as np
from datetime import timedelta
g = runpy.run_path("hindcast.py", run_name="lib")  # reaproveita dados e funções
pm, foz, RAIN, WINDOWS, H = g["pm"], g["foz"], g["RAIN"], g["WINDOWS"], g["H"]
model_forecast = g["model_forecast"]
AREAS = g["AREAS"]
TOT = sum(AREAS.values())

def basin_rain(t0, hours):
    s = 0.0
    for b, a in AREAS.items():
        s += a * sum(RAIN[b].get(t0 + timedelta(hours=h), 0.0) for h in range(hours))
    return s / TOT

def feats(t, L, future_rain=True):
    routed, _ = model_forecast(t, None, use_arrival=False)   # só a propagação da Foz, como variação
    d_route = routed[L - 1] - pm[t]
    f = [1.0,
         pm[t] - pm.get(t - timedelta(hours=6), pm[t]),
         pm[t] - pm.get(t - timedelta(hours=24), pm[t]),
         d_route,
         basin_rain(t - timedelta(hours=72), 72),
         pm[t] / 100.0]
    if future_rain:
        f.append(basin_rain(t + timedelta(hours=1), L))
    return f

for future_rain in (False, True):
    print(f"\n=== Regressão linear por antecedência ({'com' if future_rain else 'SEM'} chuva futura) — MAE fora da amostra (cm) e banda P10–P90 empírica ===")
    for L in (12, 24, 48, 72):
        data = {}
        for name, (a, b) in WINDOWS.items():
            X, y, base = [], [], []
            t = a + timedelta(hours=24)
            while t <= b:
                tgt = t + timedelta(hours=L)
                if t in pm and tgt in pm and (t - timedelta(hours=H)) in foz:
                    X.append(feats(t, L, future_rain)); y.append(pm[tgt] - pm[t]); base.append(pm[t])
                t += timedelta(hours=3)
            data[name] = (np.array(X), np.array(y), np.array(base))
        row, widths, dec_h, dec_n = [], [], 0, 0
        for test in WINDOWS:
            Xtr = np.vstack([data[n][0] for n in WINDOWS if n != test]); ytr = np.concatenate([data[n][1] for n in WINDOWS if n != test])
            coef, *_ = np.linalg.lstsq(Xtr, ytr, rcond=None)
            res_tr = ytr - Xtr @ coef
            p10, p90 = np.percentile(res_tr, [10, 90])
            Xte, yte, base = data[test]
            pred = Xte @ coef
            row.append(f"{np.mean(np.abs(pred - yte)):6.0f}")
            widths.append(p90 - p10)
            obs = base + yte; fc = base + pred
            near = ((obs >= 650) & (obs <= 950)) | ((fc >= 650) & (fc <= 950))
            dec_h += int(np.sum(((fc >= 800) == (obs >= 800)) & near)); dec_n += int(np.sum(near))
        print(f"  +{L:2d}h  MAE mai/24, set/26, out-nov/26 = {', '.join(row)}   largura P10–P90 ~{np.mean(widths):.0f} cm   acerto lado 800: {dec_h}/{dec_n} = {100*dec_h/max(dec_n,1):.0f}%")
