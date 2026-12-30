"""Água que chega a Porto Mauá na hora t + L, por hidrograma unitário (reports/atraso_criterio.md).

A água gerada da Fase 4b soma tudo o que chega em (t, t + L]. Aqui cada zona tem um hidrograma
triangular do SCS (pico em Tp, base 2,67 Tp), e a coluna é a vazão que chega *na* hora t + L. Depois
que a onda passa, a vazão cai, e a previsão pode descer.

Disponibilidade na emissão t:
- chuva até t − 2 h: pluviômetros da ANA; onde faltam, ECMWF do ``previous_dayN`` já publicado;
- chuva depois de t − 2 h: ECMWF, com o mesmo ``honest_day``;
- umidade do solo (versão B): ERA5-Land com 6 dias de atraso.
``teto=True`` troca o ECMWF pelo ERA5 da própria hora. É chuva perfeita: serve para treino antes
de 2024-02-06 e para o teto, nunca como previsão.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.backtest import config
from src.features import rain, table

# Atraso de cada zona até Porto Mauá, em horas: o mesmo da Fase 4b, fixado antes de qualquer erro.
TP_H = {
    "altouruguai_portomaua": 12, "itapiranga_altouruguai": 18, "peperi": 24, "turvo": 30, "irai_itapiranga": 30,
    "guarita": 36, "foz_irai": 42, "chapeco": 48, "varzea": 48, "acima_foz": 72,
}
GROUPS = {
    "perto": ("altouruguai_portomaua", "itapiranga_altouruguai", "peperi"),
    "meio": ("turvo", "irai_itapiranga", "guarita", "foz_irai", "chapeco", "varzea"),
    "acima_foz": ("acima_foz",),
}
BASE_FACTOR = 2.67
GAUGE_DELAY_H = config.DELAY_H["ana"]
SOIL_REF = 0.40
BETA = 2.0
RUNOFF_TARGET = 0.40
DECAY_H = table.API_DECAY_PER_DAY ** (1 / 24)
SPINUP_H = 24 * 60
PREV_START = pd.Timestamp("2024-03-01", tz="UTC")
MAX_BASE_H = int(np.ceil(BASE_FACTOR * max(TP_H.values())))


def triangle(tp_h: int) -> np.ndarray:
    """Hidrograma unitário por hora, u[k] = fração que chega k horas depois da chuva. Soma 1."""
    base = BASE_FACTOR * tp_h
    k = np.arange(0, int(np.ceil(base)) + 1, dtype=float)
    u = np.where(k <= tp_h, k / tp_h, np.clip((base - k) / (base - tp_h), 0.0, None))
    return u / u.sum()


def bucket(rain_mm: np.ndarray, start: np.ndarray | float = 0.0) -> np.ndarray:
    """Umidade antecedente (mm) no fim de cada hora: W = W·d + chuva. Eixo 0 é o tempo."""
    out = np.empty(rain_mm.shape, dtype=float)
    w = np.zeros(rain_mm.shape[1:]) + start
    for i in range(len(rain_mm)):
        w = w * DECAY_H + np.nan_to_num(rain_mm[i])
        out[i] = w
    return out


def runoff_share(wetness_mm: np.ndarray, capacity_mm: float) -> np.ndarray:
    return np.clip(np.asarray(wetness_mm, float) / capacity_mm, 0.0, 1.0) ** BETA


def capacity_from_balance(era5: pd.DataFrame, area: pd.Series, start: str = "2019-01-01", end: str = "2023-12-31") -> float:
    """Capacidade do balde que faz escorrer 40% da chuva ERA5 do período. Sai do balanço de água, não do erro."""
    zones = [z for z in TP_H if z in era5.columns]
    r = np.nan_to_num(era5[zones].to_numpy(float))
    w = bucket(r)
    before = np.vstack([np.zeros((1, len(zones))), w[:-1]])
    a = area.reindex(zones).to_numpy(float)
    keep = np.asarray((era5.index >= pd.Timestamp(start, tz="UTC")) & (era5.index <= pd.Timestamp(end, tz="UTC")))
    total = float((r[keep] * a).sum())
    lo, hi = 1.0, 2000.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        share = float((r[keep] * runoff_share(before[keep], mid) * a).sum()) / total
        lo, hi = (mid, hi) if share > RUNOFF_TARGET else (lo, mid)
    return 0.5 * (lo + hi)


def _hourly(frame: pd.DataFrame, grid: pd.DatetimeIndex) -> pd.DataFrame:
    f = frame.copy()
    f.index = f.index.tz_localize("UTC") if f.index.tz is None else f.index.tz_convert("UTC")
    return f.reindex(grid)


class Water:
    """Séries horárias por zona numa grade comum e a vazão que chega em t e em t + L para cada emissão."""

    def __init__(self, index: pd.DatetimeIndex, gauge: pd.DataFrame, prev: dict[int, pd.DataFrame], soil: pd.DataFrame,
                 area: pd.Series, capacity_mm: float, era5: pd.DataFrame | None = None, max_lead: int = config.MAX_LEAD):
        self.index = pd.DatetimeIndex(index)
        self.capacity = float(capacity_mm)
        self.area = area
        hour = pd.Timedelta(hours=1)
        back = MAX_BASE_H + GAUGE_DELAY_H + SPINUP_H + 1
        self.grid = pd.date_range(self.index.min() - back * hour, self.index.max() + (max_lead + 1) * hour, freq="h", tz="UTC")
        self.pos = self.grid.get_indexer(self.index)
        self.zones = list(TP_H)
        self.gauge = {z: _hourly(gauge, self.grid)[z].to_numpy(float) if z in gauge.columns else np.full(len(self.grid), np.nan)
                      for z in self.zones}
        self.prev = {n: {z: _hourly(prev[n][[z]], self.grid)[z].to_numpy(float) for z in self.zones} for n in prev}
        self.era5 = None if era5 is None else {z: _hourly(era5[[z]], self.grid)[z].to_numpy(float) for z in self.zones}
        if self.era5 is not None and 0 in self.prev:
            # O Previous Runs não guardou o dia 0 do começo de fev/2024. Só horas já passadas usam o dia 0.
            gap = np.asarray(self.grid < PREV_START)
            for z in self.zones:
                day0 = self.prev[0][z]
                self.prev[0][z] = np.where(gap & ~np.isfinite(day0), self.era5[z], day0)
        wet = _hourly(soil[self.zones], self.grid).ffill(limit=6).shift(table.ERA5_DELAY_H) / SOIL_REF
        self.wet = {z: wet[z].clip(0, 1.5).to_numpy(float) for z in self.zones}

    def rain_at(self, zone: str, offset: int, teto: np.ndarray) -> np.ndarray:
        """Chuva da zona na hora t + offset, só com o que a emissão t conhece. ``teto`` marca as linhas com ERA5."""
        k = self.pos + offset
        n = int(rain.honest_day(offset))
        out = np.full(len(k), np.nan)
        if n in self.prev:
            out = self.prev[n][zone][k]
        if self.era5 is not None:
            out = np.where(teto, self.era5[zone][k], out)
        if offset <= -GAUGE_DELAY_H:
            seen = self.gauge[zone][k]
            out = np.where(np.isfinite(seen), seen, out)
        return out

    def _start_bucket(self, zone: str, first: int, teto: np.ndarray) -> np.ndarray:
        """Balde na hora t + first − 1, com 60 dias de chuva já conhecida em qualquer emissão da linha."""
        known = self.gauge[zone].copy()
        fill = self.prev[0][zone] if 0 in self.prev else np.full(len(known), np.nan)
        known = np.where(np.isfinite(known), known, fill)
        if self.era5 is not None:
            with_era5 = np.where(np.isfinite(self.gauge[zone]), self.gauge[zone], self.era5[zone])
        else:
            with_era5 = known
        k = self.pos + first - 1
        a = bucket(known[:, None])[:, 0][k]
        b = bucket(with_era5[:, None])[:, 0][k]
        return np.where(teto, b, a)

    def arrivals(self, leads: tuple[int, ...], kind: str, teto: np.ndarray) -> dict[int, pd.DataFrame]:
        """Vazão (m³/s) por zona na hora t + L, para cada L (use 0 para a hora da emissão).

        ``kind``: "solo" usa a umidade ERA5-Land atrasada; "balde" usa a chuva acumulada.
        Linha com mais de 20% da chuva futura faltando fica vazia.
        """
        if kind not in ("solo", "balde"):
            raise ValueError(kind)
        teto = np.asarray(teto, bool)
        top = max(leads)
        flow = {L: {} for L in leads}
        for zone in self.zones:
            u = triangle(TP_H[zone])
            first = -(len(u) - 1)
            factor = float(self.area[zone]) / 3.6
            total = {L: np.zeros(len(self.pos)) for L in leads}
            missing = {L: np.zeros(len(self.pos)) for L in leads}
            w = self._start_bucket(zone, first, teto) if kind == "balde" else None
            for off in range(first, top + 1):
                r = self.rain_at(zone, off, teto)
                gone = ~np.isfinite(r)
                r = np.where(gone, 0.0, r)
                if kind == "balde":
                    share = runoff_share(w, self.capacity)
                    w = w * DECAY_H + r
                else:
                    # Umidade depois da emissão não está publicada: vale a da própria emissão.
                    share = np.nan_to_num(self.wet[zone][self.pos + min(off, 0)])
                made = r * share
                for L in leads:
                    lag = L - off
                    if 0 <= lag < len(u):
                        total[L] += u[lag] * made
                    if L > 0 and 0 < off <= L:
                        missing[L] += gone / L
            for L in leads:
                flow[L][zone] = np.where(missing[L] > 0.2, np.nan, total[L] * factor)
        return {L: pd.DataFrame(flow[L], index=self.index) for L in leads}


def grouped(arrivals: dict[int, pd.DataFrame], lead: int) -> pd.DataFrame:
    """Seis colunas: vazão que chega em t e em t + L, por grupo de zonas."""
    out = {}
    for name, zones in GROUPS.items():
        out[f"onda_{name}_agora"] = arrivals[0][list(zones)].sum(axis=1, min_count=len(zones))
        out[f"onda_{name}_futura"] = arrivals[lead][list(zones)].sum(axis=1, min_count=len(zones))
    return pd.DataFrame(out)
