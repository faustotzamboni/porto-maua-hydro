"""Tabela de emissões: uma linha por hora t com o que Porto Mauá publicava e o alvo em cada antecedência."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.backtest import config, data
from src.models import baselines

TREND_GROUP_CM = 10.0


def build(start: pd.Timestamp, end: pd.Timestamp, delay_h: int = config.DELAY_H["ana"], max_age_h: int = config.MAX_AGE_H,
          leads: tuple[int, ...] = config.LEADS) -> pd.DataFrame:
    """Emissões horárias em [start, end) com leitura de Porto Mauá publicada e com até ``max_age_h`` de idade.

    A cota publicada (``h0``, ``h_prev6``) vem do QC das entradas; o alvo ``y_L``, do QC completo.
    """
    pm_in = data.ana_input("74720000")
    pm = data.ana_observed("74720000")
    idx = data.hourly_grid(start, end - pd.Timedelta(hours=1))
    last = data.last_available(pm_in, idx, delay_h, max_age_h)
    df = pd.DataFrame({"h0": last.valor, "t0": last.hora}, index=idx)
    df = df[df.h0.notna()].copy()
    df["age_h"] = ((df.index - df.t0) / pd.Timedelta(hours=1)).astype(int)
    df["h_prev6"] = data.value_at(pm_in, df.t0 - pd.Timedelta(hours=baselines.TREND_WINDOW_H))
    change6 = df.h0 - df.h_prev6
    df["tendencia"] = np.select([change6 > TREND_GROUP_CM, change6 < -TREND_GROUP_CM], ["sobe", "desce"], "estavel")
    df.loc[change6.isna(), "tendencia"] = "estavel"
    for L in leads:
        df[f"y_{L}"] = data.value_at(pm, df.index + pd.Timedelta(hours=L))
    return df


def targets(df: pd.DataFrame, leads: tuple[int, ...] = config.LEADS) -> np.ndarray:
    return df[[f"y_{L}" for L in leads]].to_numpy(float)
