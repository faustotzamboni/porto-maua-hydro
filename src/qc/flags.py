"""Flags de QC sobre séries regulares. Nada é apagado: cada função devolve uma máscara booleana.

Convenções:
- ``pico_isolado`` e ``fora_faixa`` invalidam o valor na coluna ``_qc``.
- ``parado`` e ``degrau`` só marcam, porque exigem julgamento (rio parado em estiagem
  com barragem a montante existe; uma subida brusca pode ser real). Entram no inventário.
- Lacuna de até ``max_fill`` passos é preenchida por interpolação linear, exceto se o rio
  sobe através dela (lacuna em subida é dado faltante, PLANO_MESTRE, Fase 1).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def out_of_range(values: pd.Series, low: float, high: float) -> pd.Series:
    return values.notna() & ((values < low) | (values > high))


def isolated_spikes(values: pd.Series, threshold: float) -> pd.Series:
    """Valor que salta mais que ``threshold`` em relação aos dois vizinhos, que concordam entre si."""
    prev, nxt = values.shift(1), values.shift(-1)
    d1, d2 = values - prev, nxt - values
    neighbours_agree = (nxt - prev).abs() < threshold / 2
    return (d1.abs() > threshold) & (d2.abs() > threshold) & (np.sign(d1) != np.sign(d2)) & neighbours_agree


def flat_runs(values: pd.Series, index: pd.DatetimeIndex, min_hours: float) -> pd.Series:
    """Trechos com o mesmo valor por mais de ``min_hours`` (ignora NaN dentro do trecho)."""
    valid = values.dropna()
    if valid.empty:
        return pd.Series(False, index=values.index)
    run_id = (valid != valid.shift()).cumsum()
    times = pd.Series(index[values.notna().to_numpy()], index=valid.index)
    runs = times.groupby(run_id)
    span = (runs.transform("max") - runs.transform("min")).dt.total_seconds() / 3600
    flagged = pd.Series(False, index=values.index)
    flagged.loc[valid.index] = span.to_numpy() > min_hours
    return flagged


def datum_steps(values: pd.Series, jump: float, persist_steps: int, persist_shift: float) -> pd.Series:
    """Salto entre dois valores válidos seguidos maior que ``jump`` cujo nível novo persiste
    (mediana depois x antes). Registros vazios no meio não escondem o salto."""
    v = values.dropna()
    d = v.diff()
    before = v.shift(1).rolling(persist_steps, min_periods=max(2, persist_steps // 2)).median()
    after = v[::-1].rolling(persist_steps, min_periods=max(2, persist_steps // 2)).median()[::-1]
    shift = after - before
    hit = (d.abs() > jump) & (shift.abs() > persist_shift) & (np.sign(shift) == np.sign(d))
    out = pd.Series(False, index=values.index)
    out.loc[v.index] = hit.to_numpy()
    return out


def oscillation(values: pd.Series, amplitude: float, window: int = 6, min_flips: int = 2) -> pd.Series:
    """Sensor oscilando: dentro de ``window`` registros, ao menos ``min_flips`` inversões de sentido
    com saltos maiores que ``amplitude`` dos dois lados. O rio não sobe e desce assim em minutos."""
    v = values.dropna()
    d = v.diff()
    big = d.abs() > amplitude
    flip = big & big.shift(1, fill_value=False) & (np.sign(d) != np.sign(d.shift(1)))
    count = flip.astype(int).rolling(window, center=True, min_periods=1).sum()
    out = pd.Series(False, index=values.index)
    out.loc[v.index] = (count >= min_flips).to_numpy()
    return out


def fill_short_gaps(values: pd.Series, max_fill: int, max_rise: float) -> tuple[pd.Series, pd.Series]:
    """Interpola lacunas de até ``max_fill`` passos. Não preenche se o valor depois da lacuna
    passa o de antes em mais que ``max_rise`` (subida)."""
    missing = values.isna()
    group = (missing != missing.shift()).cumsum()
    sizes = missing.groupby(group).transform("sum")
    before = values.ffill().shift(1)
    after = values.bfill().shift(-1)
    gap_before = before.where(missing).groupby(group).transform("first")
    gap_after = after.where(missing).groupby(group).transform("last")
    rising = (gap_after - gap_before) > max_rise
    eligible = missing & (sizes <= max_fill) & gap_before.notna() & gap_after.notna() & ~rising
    interpolated = values.interpolate(method="linear", limit_area="inside")
    filled = values.copy()
    filled[eligible] = interpolated[eligible]
    return filled, eligible
