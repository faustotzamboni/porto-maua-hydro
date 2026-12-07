"""Prova de sanidade da Fase 2: persistência em 12 h nas janelas da auditoria.

A auditoria (``scripts/audit_2026_12/hindcast.py``) emitia a cada 3 h, em hora local UTC-3,
a partir do início da janela + 6 h, com a cota da própria hora (sem atraso de publicação) e
pontuava onde havia leitura na hora alvo. Aqui o mesmo desenho roda sobre a série processada
em UTC; divergência grande indicaria erro de alinhamento de tempo.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.backtest import config, data

LOCAL_OFFSET = pd.Timedelta(hours=3)


def window_emissions(start_local: str, end_local: str) -> pd.DatetimeIndex:
    a = pd.Timestamp(start_local).tz_localize("UTC") + LOCAL_OFFSET
    b = pd.Timestamp(end_local).tz_localize("UTC") + LOCAL_OFFSET
    return pd.date_range(a + pd.Timedelta(hours=6), b, freq="3h")


def persistence_mae(lead: int = 12, delay_h: int = 0) -> pd.DataFrame:
    pm = data.ana_observed("74720000")
    rows = []
    for name, (a, b, expected) in config.SANITY_WINDOWS.items():
        t = window_emissions(a, b)
        last = data.last_available(pm, t, delay_h, max_age_h=delay_h if delay_h else 0)
        y = data.value_at(pm, t + pd.Timedelta(hours=lead))
        ok = np.isfinite(last.valor.to_numpy()) & np.isfinite(y)
        mae = float(np.mean(np.abs(y[ok] - last.valor.to_numpy()[ok]))) if ok.any() else np.nan
        rows.append({"janela": name, "emissões": len(t), "pares": int(ok.sum()), "MAE persistência (cm)": round(mae, 1),
                     "auditoria (cm)": expected, "diferença (cm)": round(mae - expected, 1)})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    print(persistence_mae().to_string(index=False))
    print(persistence_mae(delay_h=config.DELAY_H["ana"]).to_string(index=False))
