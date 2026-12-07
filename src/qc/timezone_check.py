"""Fase 1, tarefa 2: teste empírico do fuso de cada fonte.

1. Âncora absoluta: chuva horária dos postos da ANA contra a chuva do ERA5 (Open-Meteo,
   ``timezone=GMT``) na célula mais próxima, com a série da ANA deslocada de 0 a 6 h. Pico
   perto de +3 h = relógio de Brasília; pico em 0 h = UTC.
2. Horário de verão no ONS: a hora 00-01 do dia de entrada não existe no relógio civil. Conta
   em quantos dias de entrada a hora rotulada 01:00 da Foz do Chapecó falta ou vem parcial,
   contra a taxa dos dias comuns.
3. Relativo ONS x ANA: degraus de defluência da Foz (ONS) contra o degrau de cota em
   74050000 (ANA, jusante imediata), dentro e fora do horário de verão; e defasagem até Iraí
   (74100000) a partir da ANA e a partir do ONS.
4. Falhas da ANA nas noites de transição (registros perdidos, sem hora repetida).
5. Consistência: tempos de viagem nas séries já convertidas para UTC, dentro e fora do
   horário de verão.

Saída: ``reports/fuso_horario.md``.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from src.ingest import ana, ons, openmeteo
from src.report import md_table

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "reports" / "fuso_horario.md"
SERIES_DIR = ROOT / "data" / "processed" / "series"
LAGS = range(0, 7)
# Horário de verão brasileiro (início e fim em hora local) nos anos com telemetria.
DST_PERIODS = [
    ("2012-10-21", "2013-02-17"), ("2013-10-20", "2014-02-16"), ("2014-10-19", "2015-02-22"),
    ("2015-10-18", "2016-02-21"), ("2016-10-16", "2017-02-19"), ("2017-10-15", "2018-02-18"),
    ("2018-11-04", "2019-02-17"),
]
RAIN_STATIONS = {"74720000": (-27.5781, -54.6831), "74329000": (-27.1717, -53.7097), "74500000": (-27.3019, -54.1397),
                 "74100000": (-27.1756, -53.2297), "73960000": (-27.0419, -52.9544)}


def ana_naive(code: str) -> pd.DataFrame:
    """Série bruta com o horário como a fonte deu (sem fuso), ordenada e sem duplicatas exatas."""
    df = ana.load_station(code)
    df["t"] = pd.to_datetime(df.data_hora)
    return df.sort_values("t").drop_duplicates("t").set_index("t")


def nearest_point(lat: float, lon: float) -> str:
    grid = pd.read_csv(openmeteo.GRID_CSV)
    d = (grid.lat - lat) ** 2 + ((grid.lon - lon) * np.cos(np.radians(lat))) ** 2
    return grid.point_id.iloc[int(d.argmin())]


def era5_point(point_id: str) -> pd.Series:
    frames = []
    for path in sorted((openmeteo.RAW_DIR / "era5").glob("era5_*.parquet")):
        df = pq.read_table(path, columns=["point_id", "time", "precipitation"]).to_pandas()
        frames.append(df[df.point_id == point_id])
    df = pd.concat(frames).drop_duplicates("time", keep="last")
    return df.set_index(df.time.dt.tz_localize(None)).precipitation.astype(float).sort_index()


def lagged_corr(a: pd.Series, b: pd.Series, lags=LAGS) -> pd.Series:
    """corr(a(t), b(t + lag)), as duas em índice horário."""
    out = {}
    for lag in lags:
        shifted = b.copy()
        shifted.index = shifted.index - pd.Timedelta(hours=lag)
        joined = pd.concat([a, shifted], axis=1, join="inner").dropna()
        out[lag] = joined.iloc[:, 0].corr(joined.iloc[:, 1]) if len(joined) > 100 else np.nan
    return pd.Series(out)


def peak_lag(corr: pd.Series) -> float:
    """Pico fracionário por parábola nos três pontos em volta do máximo."""
    k = corr.idxmax()
    if k - 1 not in corr.index or k + 1 not in corr.index:
        return float(k)
    a, b, c = corr[k - 1], corr[k], corr[k + 1]
    den = a - 2 * b + c
    return round(k + 0.5 * (a - c) / den, 1) if den else float(k)


def in_periods(index: pd.DatetimeIndex, periods) -> np.ndarray:
    mask = np.zeros(len(index), dtype=bool)
    for start, end in periods:
        mask |= (index >= pd.Timestamp(start)) & (index < pd.Timestamp(end))
    return mask


def station_hourly_rain(code: str) -> pd.Series:
    """Soma em (H-1h, H] no relógio da fonte."""
    s = ana_naive(code).chuva
    s = s[(s >= 0) & (s < 200)]
    return s.resample("1h", label="right", closed="right").sum(min_count=1)


def ana_vs_era5() -> pd.DataFrame:
    """Fora dos meses de verão (mar-out), para não misturar o ciclo diurno convectivo com o relógio."""
    rows = []
    for code, (lat, lon) in RAIN_STATIONS.items():
        if not (ana.RAW_DIR / code).exists():
            continue
        rain = station_hourly_rain(code)
        era = era5_point(nearest_point(lat, lon))
        part = rain[~rain.index.month.isin([11, 12, 1, 2])]
        corr = lagged_corr(part, era)
        rows.append({"posto": code, "horas": int(part.notna().sum()), "lag_pico_h": int(corr.idxmax()),
                     **{f"r_{k}h": round(v, 3) for k, v in corr.items()}})
    return pd.DataFrame(rows)


def dst_transitions() -> pd.DataFrame:
    rows = []
    for code in ("74329000", "74100000", "74500000", "74720000", "74050000"):
        if not (ana.RAW_DIR / code).exists():
            continue
        s = ana_naive(code)
        for start, end in DST_PERIODS:
            for day, kind in ((start, "entrada"), (end, "saída")):
                if kind == "entrada":
                    t0 = pd.Timestamp(day) - pd.Timedelta(hours=2)
                else:
                    t0 = pd.Timestamp(day) - pd.Timedelta(hours=3)
                w = s.loc[t0 : t0 + pd.Timedelta(hours=4)]
                if len(w) < 8:
                    continue
                steps = w.index.to_series().diff().dt.total_seconds().div(60).dropna()
                odd = steps[steps != 15]
                rows.append({"posto": code, "data": day, "transição": kind, "registros em 4 h": len(w),
                             "passos diferentes de 15 min": ", ".join(f"{t:%H:%M}: {v:.0f} min" for t, v in odd.items()) or "nenhum"})
    return pd.DataFrame(rows)


def ons_first_hour() -> tuple[pd.DataFrame, dict]:
    """Hora rotulada 01:00 da Foz do Chapecó: ausente, ou menor que 20% da média das vizinhas (parcial)."""
    s = ons_series("RIUHFC", "val_vazaodefluente")
    entries = {pd.Timestamp(start) for start, _ in DST_PERIODS}
    status = {}
    for day in s.index.normalize().unique():
        h1 = day + pd.Timedelta(hours=1)
        neighbours = s.reindex([day, day + pd.Timedelta(hours=2)])
        if h1 not in s.index:
            status[day] = "ausente"
        elif neighbours.notna().all() and neighbours.mean() > 300 and s[h1] < 0.2 * neighbours.mean():
            status[day] = f"parcial ({s[h1]:.0f} m³/s; vizinhas {neighbours.mean():.0f})"
        else:
            status[day] = "normal"
    rows = [{"dia de entrada": f"{d:%Y-%m-%d}", "hora 01:00": status.get(d, "sem dado")} for d in sorted(entries)]
    other = [v for d, v in status.items() if d not in entries]
    base = {"dias": len(other), "defeituosos": sum(v != "normal" for v in other)}
    return pd.DataFrame(rows), base


def clean_stage_diff(code: str) -> pd.Series:
    """Variação horária da cota da ANA no relógio da fonte, sem leituras fora da faixa nem saltos de mais de 100 cm/h."""
    s = ana_naive(code).nivel.dropna()
    s = s[(s.index.minute == 0) & s.between(1, 3000)].diff()
    return s[s.abs() <= 100]


def foz_steps() -> pd.DataFrame:
    """Para cada degrau de defluência > 800 m³/s no ONS, a hora (relativa) do maior degrau de cota em 74050000."""
    defl = ons_series("RIUHFC", "val_vazaodefluente")
    jump = defl.diff()
    jump = jump[(jump.abs() > 800) & (defl.shift(1) > 150) & (defl > 150)]
    stage = clean_stage_diff("74050000")
    rows = []
    for t, v in jump.items():
        w = stage[(stage.index > t - pd.Timedelta(hours=4)) & (stage.index <= t + pd.Timedelta(hours=4))]
        if len(w) < 7:
            continue
        k = (w * np.sign(v)).idxmax()
        rows.append({"dst": bool(in_periods(pd.DatetimeIndex([t]), DST_PERIODS)[0]), "lag": int((k - t) / pd.Timedelta(hours=1))})
    r = pd.DataFrame(rows)
    table = r.groupby("dst").lag.value_counts().unstack(fill_value=0).sort_index(axis=1)
    table.columns = [f"{c:+d} h" for c in table.columns]
    table.insert(0, "eventos", table.sum(axis=1))
    table.index = ["fora do horário de verão" if not d else "horário de verão" for d in table.index]
    return table.reset_index(names="período")


def irai_lags() -> pd.DataFrame:
    irai = clean_stage_diff("74100000")
    foz = clean_stage_diff("74050000")
    defl = ons_series("RIUHFC", "val_vazaodefluente").diff()
    defl = defl[defl.index >= foz.index.min()]
    rows = []
    for label, a in (("ANA 74050000 -> ANA Iraí", foz), ("ONS Foz -> ANA Iraí", defl)):
        for period, dst in (("fora do horário de verão", False), ("horário de verão", True)):
            part = a[in_periods(a.index, DST_PERIODS) == dst]
            corr = lagged_corr(part, irai, lags=range(0, 9))
            rows.append({"par (relógios das fontes)": label, "período": period, "lag_pico_h": int(corr.idxmax()),
                         "pico_fracionário_h": peak_lag(corr), "r_pico": round(corr.max(), 3)})
    return pd.DataFrame(rows)


def ons_series(reservoir: str, column: str) -> pd.Series:
    from src.qc.process import ons_instant

    df = ons.load_all()
    df = df[df.id_reservatorio.str.strip() == reservoir]
    t = ons_instant(df.din_instante)
    v = pd.to_numeric(df[column].str.replace(",", "."), errors="coerce")
    return pd.Series(v.to_numpy(), index=t).sort_index().groupby(level=0).first()


def travel_checks() -> pd.DataFrame:
    def hourly(name, column):
        df = pd.read_parquet(SERIES_DIR / f"{name}_horario.parquet", columns=["time_utc", column])
        s = df.set_index("time_utc")[column]
        s.index = s.index.tz_localize(None)
        d = s.diff()
        return d.where(d.abs() <= 100) if column == "nivel_cm" else d

    pm = hourly("ana_74720000", "nivel_cm")
    ita = hourly("ana_74329000", "nivel_cm")
    foz = hourly("ana_74050000", "nivel_cm")
    irai = hourly("ana_74100000", "nivel_cm")
    defl = hourly("ons_RIUHFC", "defluente_m3s")
    pairs = (("Foz ONS -> Foz ANA 74050000", defl, foz, range(-3, 4)), ("Foz ONS -> Iraí ANA", defl, irai, range(0, 9)),
             ("Foz ANA -> Iraí ANA", foz, irai, range(0, 9)), ("Itapiranga -> Porto Mauá (ANA x ANA)", ita, pm, range(0, 49)),
             ("Foz ONS -> Itapiranga ANA", defl, ita, range(0, 49)))
    rows = []
    for label, a, b, lags in pairs:
        for period, dst in (("fora", False), ("horário de verão", True)):
            part = a[in_periods(a.index - pd.Timedelta(hours=3), DST_PERIODS) == dst]
            corr = lagged_corr(part, b, lags=lags)
            if corr.isna().all():
                continue
            rows.append({"par (séries em UTC)": label, "período": period, "lag_pico_h": int(corr.idxmax()),
                         "pico_fracionário_h": peak_lag(corr), "r_pico": round(corr.max(), 3)})
    return pd.DataFrame(rows)


def sgb_check() -> pd.DataFrame:
    """Gráfico do SGB (epoch em UTC verdadeiro) contra a ANA convertida, por dia: fração de leituras idênticas."""
    from src.ingest import sgb

    files = sorted(sgb.RAW_DIR.glob("porto_maua_grafico_*.js"))
    if not files:
        return pd.DataFrame()
    s = sgb.stage_series(files[-1].read_text(encoding="utf-8"))
    native = pd.read_parquet(SERIES_DIR / "ana_74720000_nativo.parquet", columns=["time_utc", "nivel_cm"])
    native = native.set_index("time_utc").nivel_cm
    out = {}
    for shift in (-1, 0, 1):
        shifted = native.copy()
        shifted.index = shifted.index + pd.Timedelta(hours=shift)
        j = pd.concat({"sgb": s, "ana": shifted}, axis=1, join="inner").dropna()
        out[f"idênticas, ANA {shift:+d} h"] = (j.sgb == j.ana).groupby(j.index.date).mean().round(2)
        if shift == 0:
            out["leituras"] = j.groupby(j.index.date).size()
    table = pd.DataFrame(out)
    table.index.name = "dia (UTC)"
    return table.reset_index()[["dia (UTC)", "leituras", "idênticas, ANA -1 h", "idênticas, ANA +0 h", "idênticas, ANA +1 h"]]


def run() -> str:
    a = ana_vs_era5()
    o, base = ons_first_hour()
    s = foz_steps()
    i = irai_lags()
    t = dst_transitions()
    c = travel_checks()
    g = sgb_check()
    defective = int((o["hora 01:00"] != "normal").sum())
    rate = base["defeituosos"] / base["dias"]
    lines = [
        "# Teste empírico de fuso (Fase 1, tarefa 2)",
        "",
        "Gerado por `python -m src.qc.timezone_check`.",
        "",
        "## Conclusão",
        "",
        "- **ANA (serviço legado):** UTC-3 fixo, sem horário de verão. Conversão: somar 3 h.",
        "- **ONS (dados abertos horários):** hora civil de Brasília **com horário de verão** até fev/2019, rotulada pelo fim da hora;",
        "  a 24ª hora vem como `23:59`. Conversão pelo início da hora com `America/Sao_Paulo`; a hora que não existe (entrada) e a",
        "  que se repete (saída) ficam sem hora UTC e fora da série limpa.",
        "- **Open-Meteo:** pedido com `timezone=GMT`, já em UTC.",
        "",
        "Cadeia de evidências: (1) a ANA está no relógio de Brasília, não em UTC; (2) o ONS tem a assinatura do horário de verão",
        f"(hora 01:00 defeituosa em {defective} de {len(o)} dias de entrada, contra {rate:.1%} dos dias comuns); (3) dentro do horário",
        "de verão a ANA fica 1 h atrás do ONS na Foz e até Iraí, enquanto Foz -> Iraí só com ANA não muda. Logo a ANA não muda de",
        "relógio. As falhas da ANA nas noites de transição (seção 4) são registros perdidos, não hora civil. (4) Nos dias recentes",
        "em que o SGB mostra o mesmo sensor, a cota com epoch UTC do SGB é idêntica à da ANA convertida com UTC-3 (seção 6).",
        "",
        "## 1. ANA contra ERA5 (UTC)",
        "",
        "Chuva horária dos postos (soma em (H-1, H] no relógio da ANA), meses de mar a out, contra o ERA5 na célula mais próxima.",
        "`r_kh` = correlação com o ERA5 k horas depois. Pico em 3-4 h descarta UTC (pico seria 0 h). A hora a mais em alguns postos",
        "é compatível com a convenção de acumulação do ERA5 e com o atraso conhecido da convecção na reanálise; não é fuso.",
        "",
        md_table(a),
        "",
        "## 2. Assinatura do horário de verão no ONS",
        "",
        "Na entrada, o relógio civil pula de 00:00 para 01:00: a hora rotulada 01:00 (que cobre 00:00-01:00) não existe.",
        "Um relógio fixo não teria motivo para falhar justo nessa hora e nesses dias.",
        "",
        md_table(o),
        "",
        f"Dias comuns: {base['defeituosos']} de {base['dias']} com a hora 01:00 ausente ou parcial ({rate:.1%}).",
        "",
        "## 3. ONS contra ANA (relógios como as fontes dão)",
        "",
        "Degraus de defluência maiores que 800 m³/s na Foz do Chapecó (ONS) e a hora do maior degrau de cota em 74050000 (ANA, jusante",
        "imediata) entre -3 h e +4 h. Cotas fora de 1-3000 cm e variações acima de 100 cm/h ficam fora (a série bruta tem valores de até 65 m).",
        "Fora do horário de verão o degrau cai na mesma hora; dentro, 1 h antes no relógio da ANA: o ONS adianta 1 h e a ANA não.",
        "",
        md_table(s),
        "",
        "Defasagem até Iraí (74100000, ANA), correlação das variações horárias. Só a partir do ONS a defasagem muda no horário de verão:",
        "",
        md_table(i),
        "",
        "## 4. Falhas da ANA nas noites de transição",
        "",
        "Passos diferentes de 15 min entre registros. Não há hora repetida nem registro duplicado nas saídas, e a cota segue contínua:",
        "são registros perdidos (o sistema da ANA descarta as horas que não existem ou se repetem no relógio civil), não troca de relógio.",
        "",
        md_table(t),
        "",
        "## 5. Consistência depois da conversão (séries em UTC)",
        "",
        "Com as duas fontes em UTC, a defasagem de cada par deve ser a mesma dentro e fora do horário de verão. Diferenças menores",
        "que 1 h no pico fracionário são física (vazão de verão), não relógio. Itapiranga -> Porto Mauá no horário de verão só tem",
        "dez/2018-fev/2019 e correlação fraca.",
        "",
        md_table(c),
        "",
        "## 6. Âncora absoluta recente: gráfico do SGB",
        "",
        "O gráfico de Porto Mauá no SACE do SGB (`python -m src.ingest.sgb`, arquivo bruto mais recente em `data/raw/sgb/`) traz",
        "a cota com epoch em UTC verdadeiro. Fração de leituras idênticas à série da ANA convertida com UTC-3, deslocada de -1, 0 e",
        "+1 h. Nos dias em que o SGB mostra o mesmo sensor da ANA, 100% das leituras batem com deslocamento 0. Nos outros dias nenhum",
        "deslocamento bate em todas as leituras (o gráfico do SGB tem dois sensores: WEB, que vem da ANA, e DIR, via GOES; a",
        "coincidência parcial com +1 h nesses dias fica para conferir quando o SGB entrar como fonte).",
        "",
        md_table(g) if len(g) else "Sem arquivo do SGB.",
        "",
    ]
    text = "\n".join(lines)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    print(run())
