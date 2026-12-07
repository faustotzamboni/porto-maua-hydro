"""Deriva do sensor de nível contra a cota diária consistida do HidroWeb.

A consistida é a referência oficial da ANA (média das leituras de 7 h e 17 h, já corrigida).
A diferença diária telemetria − consistida tem mediana ~0 cm em 2020-03..2023-12; em
2019-08-20..2020-02-12 ela sobe aos poucos de +15 a +50 cm e some depois de uma lacuna de 8 h
(recalibração). Isso é deriva do sensor, não cheia nem troca de zero.

A correção é a mediana móvel centrada da diferença diária, calculada dentro de cada trecho
contínuo da telemetria (a recalibração acontece numa lacuna, e a mediana não pode atravessá-la).
Só vale onde existe a consistida e onde a mediana passa de ``MIN_ABS_CM``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

LOCAL_OFFSET_H = 3
GAP_H = 6.0
WINDOW_D = 15
MIN_DAYS = 5
MIN_HOURS_PER_DAY = 12
MIN_ABS_CM = 5.0


def local_day(time_utc: pd.Series) -> pd.Series:
    return (time_utc.dt.tz_convert(None) - pd.Timedelta(hours=LOCAL_OFFSET_H)).dt.normalize()


def drift_offsets(time_utc: pd.Series, stage: pd.Series, daily_ref: pd.Series,
                  gap_h: float = GAP_H, window_d: int = WINDOW_D, min_days: int = MIN_DAYS,
                  min_hours: int = MIN_HOURS_PER_DAY, min_abs: float = MIN_ABS_CM) -> pd.Series:
    """Correção em cm a subtrair de cada hora (0 onde não há correção).

    ``time_utc``/``stage``: série horária (só horas observadas têm valor).
    ``daily_ref``: cota diária consistida, indexada pelo dia local (UTC−3).
    """
    df = pd.DataFrame({"time_utc": time_utc.to_numpy(), "stage": stage.to_numpy()})
    ok = df.stage.notna()
    times = df.time_utc.where(ok)
    gap = times.ffill().diff().dt.total_seconds().div(3600).where(ok) > gap_h
    df["segment"] = gap.cumsum().where(ok).ffill()
    df["day"] = local_day(df.time_utc)
    offset = pd.Series(0.0, index=df.index)
    ref = daily_ref[~daily_ref.index.duplicated(keep="last")]
    for _, seg in df[ok].groupby("segment"):
        by_day = seg.groupby("day").stage.agg(["mean", "count"])
        mean = by_day["mean"].where(by_day["count"] >= min_hours)
        diff = (mean - ref.reindex(mean.index)).dropna()
        if len(diff) < min_days:
            continue
        days = pd.date_range(diff.index.min(), diff.index.max(), freq="D")
        med = diff.reindex(days).rolling(window_d, center=True, min_periods=min_days).median()
        med = med.interpolate(limit_area="inside")
        per_day = med.reindex(seg.day.unique())
        covered = per_day.index[(per_day.index >= days[0]) & (per_day.index <= days[-1])]
        per_day = per_day.reindex(covered)
        per_day = per_day.where(per_day.abs() >= min_abs)
        values = seg.day.map(per_day)
        offset.loc[seg.index] = values.fillna(0.0).to_numpy()
    return pd.Series(np.round(offset.to_numpy(), 1), index=stage.index)
