"""Modelo legado (congelado em ``legacy/``) rodado em cada emissão do histórico.

Reproduz ``model_forecast(t, tau=6)`` e ``model_with_rain(t, tau=6, include_past=False)`` de
``scripts/audit_2026_12/hindcast.py``, com as funções e os parâmetros de ``legacy/`` sem mudança.
Diferenças, todas de disponibilidade:
- a origem do legado é a hora da última leitura de Porto Mauá publicada (t0), e a previsão
  para t + L é a do passo L + (t − t0);
- a defluência da Foz entra até a última hora publicada pelo ONS e depois fica constante,
  como o legado já fazia com o futuro;
- Itapiranga entra até a última leitura publicada.
A chuva dos afluentes vem das zonas HydroBASINS com o mesmo nome (a auditoria usava 12 pontos).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from legacy.models.hydrology_physics import (
    RatingCurve, adjust_curve_number, cumulative_effective_rainfall_mm, large_basin_time_to_peak_hours, muskingum_cunge,
    nudge_stage, potential_retention_mm, route_muskingum, stage_arrival_cm, staff_stage_cm, triangular_unit_hydrograph,
)

ROOT = Path(__file__).resolve().parents[2]
H = 120
TAU_H = 6.0
ITA_LAG_H = 13
# afluente do legado -> zona HydroBASINS (data/processed/basins/zones.csv)
TRIBUTARY_ZONES = {"Chapecó": "chapeco", "Várzea": "varzea", "Guarita": "guarita", "Turvo": "turvo", "Peperi-Guaçu": "peperi"}
UPSTREAM_ZONE = "acima_foz"
AREAS = {"Chapecó": 8240.0, "Várzea": 5340.0, "Guarita": 2020.0, "Turvo": 1540.0, "Peperi-Guaçu": 2090.0}


@lru_cache(maxsize=1)
def params() -> dict:
    out = {}
    for line in (ROOT / "legacy" / "config" / "calibrated_parameters.yaml").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            k, v = line.split(":", 1)
            try:
                out[k.strip()] = float(v)
            except ValueError:
                pass
    return out


@lru_cache(maxsize=1)
def rating() -> RatingCurve:
    p = params()
    return RatingCurve(p["rating_a"], p["rating_b"], p["rating_h0_cm"])


@lru_cache(maxsize=1)
def unit_hydrographs() -> tuple[dict[str, np.ndarray], np.ndarray]:
    p = params()
    uh = {b: np.array(triangular_unit_hydrograph(a, large_basin_time_to_peak_hours(a) * p["tributary_peak_factor"])) for b, a in AREAS.items()}
    up = np.array(triangular_unit_hydrograph(p["foz_drainage_km2"], large_basin_time_to_peak_hours(p["foz_drainage_km2"])))
    return uh, up


def _convolve(eff: list[float], uh: np.ndarray, horizon: int) -> np.ndarray:
    """Mesma soma de ``convolve_hydrograph`` do legado, com numpy."""
    return np.convolve(np.asarray(eff, float), uh)[:horizon]


def _schemes(foz_hist: list[float]):
    p = params()
    ref = sorted(foz_hist[-24:])[12]
    s1 = muskingum_cunge(p["reach_foz_itapiranga_m"], ref, p["bed_width_m"], p["manning_n"], p["channel_slope"], rating=rating())
    s2 = muskingum_cunge(p["reach_itapiranga_porto_maua_m"], ref, p["bed_width_m"], p["manning_n"], p["channel_slope"], rating=rating())
    return s1, s2


def forecast(h0: float, foz_hist: list[float], ita_hist: list[tuple], origin, rain: dict | None = None) -> np.ndarray:
    """Cota prevista nos passos 1..H a partir da origem (hora da leitura ``h0``).

    ``foz_hist``: H valores horários da defluência até a origem (o último é o da origem).
    ``ita_hist``: [(hora, cota)] de Itapiranga publicados até a emissão.
    ``rain``: None (legado sem chuva) ou dict com ``future`` {zona: H valores a partir de origem + 1 h}
    e ``ante`` {zona: 120 valores antes de origem + 1 h}.
    """
    p = params()
    last_q = foz_hist[-1]
    s1, s2 = _schemes(foz_hist)
    if rain is None:
        future = [last_q] * H
        routed = route_muskingum(route_muskingum(foz_hist + future, s1), s2)
        stage = np.array(staff_stage_cm(routed, rating()))
    else:
        uh, uh_up = unit_hydrographs()
        up_eff = cumulative_effective_rainfall_mm(list(rain["future"][UPSTREAM_ZONE]), potential_retention_mm(p["curve_number"]))
        inc = _convolve(up_eff, uh_up, H)
        future = [last_q + x for x in inc]
        routed = np.array(route_muskingum(route_muskingum(foz_hist + future, s1), s2))
        for name, zone in TRIBUTARY_ZONES.items():
            cn = adjust_curve_number(p["curve_number"], float(np.sum(rain["ante"][zone])), growing_season=True)
            eff = cumulative_effective_rainfall_mm(list(rain["future"][zone]), potential_retention_mm(cn))
            routed[H:] += _convolve(eff, uh[name], H)
        stage = np.array(staff_stage_cm(list(routed), rating()))
    resid = h0 - stage[H - 1]
    fut = list(stage[-H:])
    nudged = np.array(nudge_stage(fut, resid, [h + 1.0 for h in range(H)], tau_hours=TAU_H))
    arr = stage_arrival_cm(ita_hist, origin, H, lag_hours=ITA_LAG_H)
    return nudged + np.array(arr)


def run(emissions: pd.DataFrame, foz: pd.Series, ita: pd.Series, leads: tuple[int, ...], ons_delay_h: int, ana_delay_h: int,
        rain_fn=None) -> np.ndarray:
    """``emissions``: índice t, colunas ``h0`` e ``t0``. ``foz``/``ita``: séries horárias observadas.

    ``rain_fn(t, t0)`` devolve o dict de chuva do ``forecast`` ou None.
    """
    hour = pd.Timedelta(hours=1)
    base = foz.index[0]
    foz_vals = foz.to_numpy(float)
    observed = np.isfinite(foz_vals)
    obs_pos = np.flatnonzero(observed)
    foz_ff = foz.ffill().to_numpy(float)
    ita_obs = ita.dropna()
    ita_times = ita_obs.index
    ita_naive = ita_times.tz_convert(None).to_pydatetime()
    ita_vals = ita_obs.to_numpy(float)
    out = np.full((len(emissions), len(leads)), np.nan)
    lead_arr = np.asarray(leads)
    for i, (t, h0, t0) in enumerate(zip(emissions.index, emissions.h0.to_numpy(float), emissions.t0)):
        p0 = int((t0 - base) / hour)
        cutoff = int((t - pd.Timedelta(hours=ons_delay_h) - base) / hour)
        k = obs_pos.searchsorted(min(cutoff, len(foz_vals) - 1), side="right") - 1
        if k < 0 or p0 - H + 1 < 0:
            continue
        last = min(obs_pos[k], p0)
        pos = np.minimum(np.arange(p0 - H + 1, p0 + 1), last)
        hist = foz_ff[pos]
        if np.isnan(hist).any():
            continue
        a = ita_times.searchsorted(t0 - pd.Timedelta(days=3), side="left")
        b = ita_times.searchsorted(t - pd.Timedelta(hours=ana_delay_h), side="right")
        ita_hist = list(zip(ita_naive[a:b], ita_vals[a:b]))
        rain = None
        if rain_fn is not None:
            rain = rain_fn(t, t0)
            if rain is None:
                continue
        fc = forecast(h0, list(hist), ita_hist, t0.tz_convert(None).to_pydatetime(), rain)
        steps = lead_arr + int((t - t0) / hour)
        ok = steps <= H
        out[i, ok] = fc[steps[ok] - 1]
    return out
