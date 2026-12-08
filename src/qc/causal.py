"""QC causal das cotas: cada registro é julgado só com o que existia até ele, como o produto consegue ao vivo.

As features e a cota publicada na emissão usam esta versão; o alvo do backtest segue com o QC completo
(``src/qc/process.py``). Diferenças para o QC completo:
- pico isolado: exige a leitura seguinte, que ainda não existe; não é aplicado;
- oscilação: a janela de 6 registros termina no registro (no completo, é centrada);
- travado: o registro só é invalidado depois que o mesmo valor já dura mais de 72 h (no completo, o trecho
  inteiro, desde a primeira leitura);
- deriva do sensor: sem correção, porque a cota consistida do HidroWeb só sai anos depois;
- lacunas curtas: o preenchimento usa a leitura posterior; as horas ``interp`` já ficam fora das features.
Fora de faixa é ponto a ponto e não muda.

Saída: ``data/processed/series/ana_<codigo>_horario_causal.parquet``, com as mesmas colunas da série completa
(``correcao_cm`` = 0). Rodar com ``python -m src.qc.causal`` depois de ``python -m src.qc.process``.
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from src.qc import process

SUFFIX = "_causal"


def oscillation_trailing(values: pd.Series, amplitude: float, window: int = 6, min_flips: int = 2) -> pd.Series:
    """Como ``flags.oscillation``, mas contando as inversões só nos ``window`` registros que terminam no atual."""
    v = values.dropna()
    d = v.diff()
    big = d.abs() > amplitude
    flip = big & big.shift(1, fill_value=False) & (np.sign(d) != np.sign(d.shift(1)))
    count = flip.astype(int).rolling(window, min_periods=1).sum()
    out = pd.Series(False, index=values.index)
    out.loc[v.index] = (count >= min_flips).to_numpy()
    return out


def frozen_so_far(values: pd.Series, index: pd.DatetimeIndex, min_hours: float) -> pd.Series:
    """Registro cujo valor já se repete há mais de ``min_hours``, contando do início do trecho até ele (ignora NaN)."""
    valid = values.dropna()
    out = pd.Series(False, index=values.index)
    if valid.empty:
        return out
    run_id = (valid != valid.shift()).cumsum()
    times = pd.Series(index[values.notna().to_numpy()], index=valid.index)
    since = (times - times.groupby(run_id).transform("min")).dt.total_seconds() / 3600
    out.loc[valid.index] = since.to_numpy() > min_hours
    return out


def native_flags(native: pd.DataFrame, qc: process.StageQC) -> pd.DataFrame:
    """Troca as flags que olham o futuro pelas versões causais (``native`` vem de ``process.ana_native``)."""
    out = native.copy()
    valid = out.nivel_cm.where(~out.fora_faixa)
    idx = pd.DatetimeIndex(out.time_utc)
    out["pico_isolado"] = False
    out["oscilacao"] = oscillation_trailing(valid, qc.oscillation_cm)
    out["travado"] = frozen_so_far(valid, idx, qc.frozen_hours)
    out["parado"] = frozen_so_far(valid, idx, qc.flat_hours)
    out["degrau"] = False
    return out


def hourly(native: pd.DataFrame, qc: process.StageQC) -> pd.DataFrame:
    return process.ana_hourly(native_flags(native, qc), qc, daily_ref=None)


def process_ana(code: str) -> dict:
    qc = process.STAGE_QC.get(code, process.StageQC())
    out = hourly(process.ana_native(code, qc), qc)
    out.to_parquet(process.OUT_DIR / f"ana_{code}_horario{SUFFIX}.parquet", index=False, compression="zstd")
    full = pd.read_parquet(process.OUT_DIR / f"ana_{code}_horario.parquet", columns=["time_utc", "nivel_cm", "origem"])
    m = out.merge(full, on="time_utc", suffixes=("", "_completo"))
    obs = ("obs", "obs_vizinho")
    a = m.nivel_cm.where(m.origem.isin(obs))
    b = m.nivel_cm_completo.where(m.origem_completo.isin(obs))
    return {"serie": f"ana_{code}", "horas obs causal": int(a.notna().sum()), "horas obs completo": int(b.notna().sum()),
            "só no causal": int((a.notna() & b.isna()).sum()), "só no completo": int((a.isna() & b.notna()).sum()),
            "valor difere > 1 cm": int(((a - b).abs() > 1).sum()), "maior diferença (cm)": float((a - b).abs().max())}


def run(codes: list[str] | None = None) -> pd.DataFrame:
    from src.ingest import ana

    rows = []
    for code in codes or list(ana.STATIONS):
        if (process.OUT_DIR / f"ana_{code}_horario.parquet").exists():
            rows.append(process_ana(code))
            print(rows[-1], flush=True)
    return pd.DataFrame(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="QC causal das cotas ANA (o que o produto consegue ao vivo)")
    parser.add_argument("codes", nargs="*")
    args = parser.parse_args()
    run(args.codes or None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
