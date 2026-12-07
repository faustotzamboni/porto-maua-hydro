"""Hindcast offline: compara o modelo atual com baselines simples nas 3 janelas com dados."""
from __future__ import annotations

import csv
import json
import math
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(r"C:\Users\User\OneDrive\Documentos\CursorCode\pessoal- balsa\porto_maua_hydro")
sys.path.insert(0, str(ROOT))

from legacy.models.hydrology_physics import (  # noqa: E402
    RatingCurve, muskingum_cunge, route_muskingum, staff_stage_cm, nudge_stage,
    stage_arrival_cm, discharge_from_stage_m3s, stage_from_discharge_cm,
    cumulative_effective_rainfall_mm, potential_retention_mm, adjust_curve_number,
    convolve_hydrograph, triangular_unit_hydrograph, large_basin_time_to_peak_hours,
    outlet_discharge,
)

P = {}
for line in (ROOT / "legacy" / "config" / "calibrated_parameters.yaml").read_text(encoding="utf-8").splitlines():
    if line and not line.startswith("#"):
        k, v = line.split(":", 1)
        try:
            P[k.strip()] = float(v)
        except ValueError:
            pass
RATING = RatingCurve(P["rating_a"], P["rating_b"], P["rating_h0_cm"])
SHUT = 800.0


def read(path, minute_zero=False):
    out = []
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            ts = datetime.strptime(list(r.values())[0], "%Y-%m-%d %H:%M:%S")
            out.append((ts, float(list(r.values())[1])))
    return out


def hourly(rows):
    acc = defaultdict(list)
    for ts, v in rows:
        acc[ts.replace(minute=0, second=0)].append(v)
    return {k: sum(v) / len(v) for k, v in acc.items()}


pm = {}
for f in ("ana_74720000_stage.csv", "ana_74720000_stage_202609.csv"):
    pm.update(hourly(read(ROOT / "data" / "raw" / f)))
ita_rows = read(ROOT / "data" / "raw" / "ana_74329000_stage.csv")
ita = hourly(ita_rows)
foz_raw = {ts: v for ts, v in read(ROOT / "data" / "raw" / "ons_RIUHFC_outflow.csv") if ts.minute == 0}
t0, t1 = min(foz_raw), max(foz_raw)
foz, last, t = {}, None, t0
while t <= t1:
    last = foz_raw.get(t, last)
    foz[t] = last
    t += timedelta(hours=1)

WINDOWS = {
    "mai/2024": (datetime(2024, 4, 26), datetime(2024, 5, 16, 23)),
    "set/2026": (datetime(2026, 9, 8), datetime(2026, 9, 22, 23)),
    "out-nov/2026": (datetime(2026, 10, 29), datetime(2026, 11, 9, 9)),
}
LEADS = (12, 24, 48, 72)
H = 120

# ---------- correlação Foz defasada x régua ----------
print("== Quanto da cota em Porto Mauá a vazão da Foz (defasada) explica ==")
for name, (a, b) in WINDOWS.items():
    best = None
    for lag in range(10, 45):
        xs, ys = [], []
        t = a
        while t <= b:
            if t in pm and (t - timedelta(hours=lag)) in foz:
                xs.append(stage_from_discharge_cm(foz[t - timedelta(hours=lag)], RATING))
                ys.append(pm[t])
            t += timedelta(hours=1)
        if len(xs) < 48:
            continue
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        r = cov / math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
        bias = sum(y - x for x, y in zip(xs, ys)) / len(xs)
        if best is None or r > best[1]:
            best = (lag, r, bias, len(xs))
    print(f"  {name}: lag*={best[0]} h  r={best[1]:.3f}  "
          f"cota obs - cota(Foz pela curva-chave) = {best[2]:+.0f} cm em média  n={best[3]}")


def model_forecast(t, tau, use_arrival=True, rain=None):
    """Replica o laço de forecast.py para uma emissão em t, sem chuva futura (ou com chuva dada)."""
    hist = [foz[t - timedelta(hours=k)] for k in range(H - 1, -1, -1)]
    last_q = hist[-1]
    ref = sorted(hist[-24:])[12]
    s1 = muskingum_cunge(P["reach_foz_itapiranga_m"], ref, P["bed_width_m"], P["manning_n"], P["channel_slope"], rating=RATING)
    s2 = muskingum_cunge(P["reach_itapiranga_porto_maua_m"], ref, P["bed_width_m"], P["manning_n"], P["channel_slope"], rating=RATING)
    future = [last_q] * H
    routed = route_muskingum(route_muskingum(hist + future, s1), s2)
    stage = staff_stage_cm(routed, RATING)
    sim_now = stage[len(hist) - 1]
    resid = pm[t] - sim_now
    leads = [h + 1.0 for h in range(H)]
    fut = stage[-H:]
    if tau is None:
        nudged = [s + resid for s in fut]
    else:
        nudged = nudge_stage(fut, resid, leads, tau_hours=tau)
    if use_arrival:
        ita_hist = [(ts, v) for ts, v in ita_rows if t - timedelta(days=3) <= ts <= t]
        arr = stage_arrival_cm(ita_hist, t, H, lag_hours=13)
        nudged = [s + e for s, e in zip(nudged, arr)]
    return nudged, resid


def persistence(t):
    return [pm[t]] * H


def trend_damped(t):
    """Tendência das últimas 6 h, amortecida (meia-vida 12 h)."""
    prev = pm.get(t - timedelta(hours=6))
    if prev is None:
        return persistence(t)
    rate = (pm[t] - prev) / 6.0
    out, acc = [], 0.0
    for h in range(1, H + 1):
        acc += rate * math.exp(-h / 12.0 * math.log(2))
        out.append(pm[t] + acc)
    return out


# ---------- chuva de arquivo (Open-Meteo), média dos pontos de cada sub-bacia ----------
SCR = Path(__file__).parent
GROUPS = {"Chapecó": [0, 1, 2, 3], "Várzea": [4, 5, 6], "Peperi-Guaçu": [7, 8], "Guarita": [9], "Turvo": [10], "_up": [11]}
AREAS = {"Chapecó": 8240.0, "Várzea": 5340.0, "Guarita": 2020.0, "Turvo": 1540.0, "Peperi-Guaçu": 2090.0}
RAIN = defaultdict(dict)  # basin -> {datetime: mm}
for wf in ("rain_w1.json", "rain_w2.json", "rain_w3.json"):
    pts = json.load(open(SCR / wf))
    times = [datetime.strptime(s, "%Y-%m-%dT%H:%M") for s in pts[0]["hourly"]["time"]]
    for basin, idx in GROUPS.items():
        for k, ts in enumerate(times):
            vals = [pts[i]["hourly"]["precipitation"][k] or 0.0 for i in idx]
            RAIN[basin][ts] = max(0.0, sum(vals) / len(vals))
UH = {b: triangular_unit_hydrograph(a, large_basin_time_to_peak_hours(a) * P["tributary_peak_factor"]) for b, a in AREAS.items()}
UH_UP = triangular_unit_hydrograph(P["foz_drainage_km2"], large_basin_time_to_peak_hours(P["foz_drainage_km2"]))


def rain_series(basin, start, hours):
    return [RAIN[basin].get(start + timedelta(hours=h), 0.0) for h in range(hours)]


def model_with_rain(t, tau, include_past):
    hist = [foz[t - timedelta(hours=k)] for k in range(H - 1, -1, -1)]
    last_q = hist[-1]
    ref = sorted(hist[-24:])[12]
    s1 = muskingum_cunge(P["reach_foz_itapiranga_m"], ref, P["bed_width_m"], P["manning_n"], P["channel_slope"], rating=RATING)
    s2 = muskingum_cunge(P["reach_itapiranga_porto_maua_m"], ref, P["bed_width_m"], P["manning_n"], P["channel_slope"], rating=RATING)
    origin = t + timedelta(hours=1)
    up_eff = cumulative_effective_rainfall_mm(rain_series("_up", origin, H), potential_retention_mm(P["curve_number"]))
    inc = convolve_hydrograph(up_eff, UH_UP, H)
    future = [last_q + x for x in inc]
    routed = route_muskingum(route_muskingum(hist + future, s1), s2)
    tribs = []
    for b in AREAS:
        if include_past:
            start = origin - timedelta(hours=H)
            ante = sum(rain_series(b, start - timedelta(hours=120), 120))
            cn = adjust_curve_number(P["curve_number"], ante, growing_season=True)
            eff = cumulative_effective_rainfall_mm(rain_series(b, start, 2 * H), potential_retention_mm(cn))
            tribs.append(convolve_hydrograph(eff, UH[b], 2 * H))
        else:
            ante = sum(rain_series(b, origin - timedelta(hours=120), 120))
            cn = adjust_curve_number(P["curve_number"], ante, growing_season=True)
            eff = cumulative_effective_rainfall_mm(rain_series(b, origin, H), potential_retention_mm(cn))
            tribs.append([0.0] * H + convolve_hydrograph(eff, UH[b], H))
    stage = staff_stage_cm(outlet_discharge(routed, tribs), RATING)
    resid = pm[t] - stage[H - 1]
    fut = stage[-H:]
    leads = [h + 1.0 for h in range(H)]
    nudged = [s + resid for s in fut] if tau is None else nudge_stage(fut, resid, leads, tau_hours=tau)
    ita_hist = [(ts, v) for ts, v in ita_rows if t - timedelta(days=3) <= ts <= t]
    arr = stage_arrival_cm(ita_hist, t, H, lag_hours=13)
    return [s + e for s, e in zip(nudged, arr)]


methods = {
    "Persistência (cota de agora)": lambda t: persistence(t),
    "Tendência amortecida 6h": lambda t: trend_damped(t),
    "Modelo atual sem chuva (tau=6h)": lambda t: model_forecast(t, 6.0)[0],
    "Modelo, resíduo mantido (tau=inf)": lambda t: model_forecast(t, None)[0],
    "Modelo atual + chuva PERFEITA": lambda t: model_with_rain(t, 6.0, False),
    "Chuva perfeita + chuva passada, tau=inf": lambda t: model_with_rain(t, None, True),
}

results = {m: {name: {L: [] for L in LEADS} for name in WINDOWS} for m in methods}
residuals = {name: [] for name in WINDOWS}
for name, (a, b) in WINDOWS.items():
    t = a + timedelta(hours=6)
    while t <= b:
        if t in pm and (t - timedelta(hours=H)) in foz:
            for m, fn in methods.items():
                fc = fn(t)
                for L in LEADS:
                    tgt = t + timedelta(hours=L)
                    if tgt in pm:
                        results[m][name][L].append((fc[L - 1], pm[tgt], pm[t]))
            residuals[name].append(model_forecast(t, 6.0)[1])
        t += timedelta(hours=3)

print("\n== Resíduo do modelo na régua no instante de emissão (obs - simulado) ==")
for name, r in residuals.items():
    r_sorted = sorted(r)
    print(f"  {name}: mediana {r_sorted[len(r)//2]:+.0f} cm, min {r_sorted[0]:+.0f}, max {r_sorted[-1]:+.0f}")


def mae(rows):
    return sum(abs(f - o) for f, o, _ in rows) / len(rows) if rows else float("nan")


def decision(rows):
    # acerto do lado do limiar de 800 cm, só onde a decisão não é trivial (obs ou previsão em 650-950)
    hits = tot = 0
    for f, o, _ in rows:
        if 650 <= o <= 950 or 650 <= f <= 950:
            tot += 1
            hits += (f >= SHUT) == (o >= SHUT)
    return hits, tot


print("\n== MAE (cm) por antecedência, emissões a cada 3 h ==")
header = "método".ljust(36) + "".join(f"{name:>16}" for name in WINDOWS)
for L in LEADS:
    print(f"\n+{L} h")
    print("  " + header)
    for m in methods:
        cells = []
        for name in WINDOWS:
            rows = results[m][name][L]
            cells.append(f"{mae(rows):8.0f} (n={len(rows):3d})")
        print("  " + m.ljust(36) + "".join(f"{c:>16}" for c in cells))

print("\n== Acerto do lado do limiar 800 cm (só casos perto do limiar: obs ou previsão entre 650 e 950) ==")
for L in (24, 48):
    print(f"+{L} h")
    for m in methods:
        h = t_ = 0
        for name in WINDOWS:
            a_, b_ = decision(results[m][name][L])
            h += a_
            t_ += b_
        print(f"  {m.ljust(36)} {h}/{t_} = {100*h/max(t_,1):.0f}%")

json.dump({m: {n: {str(L): results[m][n][L] for L in LEADS} for n in WINDOWS} for m in methods},
          open(Path(__file__).with_name("hindcast_results.json"), "w"), default=str)
