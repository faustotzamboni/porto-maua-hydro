"""Série histórica da cota de Porto Mauá para a página: hora em hora desde dezembro de 2018.

O arquivo ``site/historico.json`` vai para o branch ``previsao`` junto do painel e a rodada seguinte
o lê de volta. Isso importa porque o runner do Actions só tem no disco o bruto que está no git: sem
o arquivo, os dias entre o último envio do bruto e hoje sumiriam do gráfico.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import data
from src.product import model

FILE = model.ROOT / "site" / "historico.json"
STATION = "74720000"
STOP_CM = 800
# Duas passagens de 800 cm com menos de 72 h entre elas contam como uma cheia só.
EVENT_GAP_H = 72


def _empty() -> pd.Series:
    return pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))


def load(path: Path = FILE) -> pd.Series:
    if not path.exists():
        return _empty()
    raw = json.loads(path.read_text(encoding="utf-8"))
    index = pd.date_range(pd.Timestamp(raw["inicio"]), periods=len(raw["cm"]), freq="1h")
    return pd.Series(pd.to_numeric(pd.Series(raw["cm"], dtype=object), errors="coerce").to_numpy(float), index=index)


def dump(series: pd.Series, path: Path = FILE) -> Path:
    levels = [None if not np.isfinite(v) else int(round(v)) for v in series.to_numpy(float)]
    payload = {"inicio": series.index[0].strftime("%Y-%m-%dT%H:%M:%SZ"), "passo_h": 1, "cm": levels}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return path


def merge(old: pd.Series, new: pd.Series) -> pd.Series:
    """A leitura mais nova vence; a hora que só o arquivo antigo tem continua. Grade horária completa."""
    parts = [s.dropna() for s in (new, old) if len(s.dropna())]
    if not parts:
        return _empty()
    joined = pd.concat(parts)
    return joined[~joined.index.duplicated(keep="first")].sort_index().asfreq("1h")


def update(path: Path = FILE) -> pd.Series:
    """Junta o arquivo com o que há no disco. Regrava só quando entra um dia novo, para o git não crescer."""
    old = load(path)
    series = merge(old, data.ana_observed(STATION))
    if len(series) and (not len(old) or series.index[-1].floor("D") > old.index[-1].floor("D")):
        dump(series, path)
    return series


def with_observed(series: pd.Series, observed: list[dict]) -> pd.Series:
    """Acrescenta as horas cheias que a própria página traz (última semana)."""
    if not observed:
        return series
    tail = pd.Series([float(item["cm"]) for item in observed], index=pd.DatetimeIndex([pd.Timestamp(i["t"]) for i in observed]))
    tail = tail[(tail.index.minute == 0) & (tail.index.second == 0)]
    return merge(tail, series)


def floods(series: pd.Series, level: float = STOP_CM) -> list[dict]:
    """Passagens da cota de parada, da mais nova para a mais velha. Só conta hora com leitura."""
    high = series.dropna()
    high = high[high >= level]
    if high.empty:
        return []
    group = (high.index.to_series().diff() > pd.Timedelta(hours=EVENT_GAP_H)).cumsum().to_numpy()
    out = []
    for _key, block in high.groupby(group):
        out.append({"inicio": block.index[0], "fim": block.index[-1], "pico_em": block.idxmax(),
                    "pico_cm": float(block.max()), "horas": int(len(block))})
    return out[::-1]
