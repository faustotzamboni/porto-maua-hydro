import json

import numpy as np
import pandas as pd
import pytest

from src.backtest import config, emissions, methods
from src.features import table
from src.models import ladder
from src.ingest import climars
from src.product import forecast, model, panel, verify


def _const(family: str, lead: int, columns: tuple[str, ...], intercept: float, rain_coef: float = 0.0) -> model.Fitted:
    coef = np.zeros((len(columns) + 1, len(config.QUANTILES)))
    coef[-1, :] = intercept
    if "chuva_prev_ecmwf_inc" in columns:
        coef[columns.index("chuva_prev_ecmwf_inc"), :] = rain_coef
    zeros = np.zeros(len(columns))
    return model.Fitted(family, lead, "au_ita", columns, zeros, np.ones(len(columns)), coef, zeros)


def _bundle() -> tuple[model.Bundle, pd.Series]:
    base_cols = ("au_h", "ita_h")
    rain_cols = base_cols + tuple(ladder.ECMWF)
    fitted = {}
    conformal = {}
    for lead in config.LEADS:
        fitted[("base", lead, "au_ita")] = _const("base", lead, base_cols, intercept=lead)
        conformal[("base", lead)] = {None: np.zeros(len(config.QUANTILES))}
    for lead in model.RAIN_LEADS:
        fitted[("ecmwf", lead, "au_ita")] = _const("ecmwf", lead, rain_cols, intercept=0.0, rain_coef=1.0)
        conformal[("ecmwf", lead)] = {None: np.zeros(len(config.QUANTILES))}
    row = pd.Series({c: 0.0 for c in rain_cols})
    row["au_h"] = 400.0
    row["ita_h"] = 500.0
    row["chuva_prev_ecmwf_inc"] = 30.0
    row["tem_prev_ecmwf"] = 1.0
    rows = {lead: row for lead in config.LEADS}
    return model.Bundle(fitted, conformal, {"procedimento": "teste"}), rows


def test_hourly_interpolates_and_splits_the_rain_lines():
    bundle, rows = _bundle()
    h0 = 500.0
    hours, rain_ok, _reserva = forecast.hourly(bundle, rows, h0, "estavel")
    assert rain_ok is True
    by_h = {item["h"]: item for item in hours}
    assert list(by_h) == list(range(0, 73))
    assert by_h[0]["p50"] == 500.0
    assert by_h[0]["p800"] == 0.0
    assert by_h[2]["p50"] == pytest.approx(502.0)
    assert by_h[2]["linha"] == "m1"
    assert by_h[2]["sem_chuva"] is None
    assert by_h[36]["p50"] == pytest.approx(536.0)
    assert by_h[42]["linha"] == "transicao"
    assert by_h[42]["p50"] == pytest.approx(533.0)
    assert by_h[48]["linha"] == "com_chuva"
    assert by_h[48]["p50"] == pytest.approx(530.0)
    assert by_h[48]["sem_chuva"]["p50"] == pytest.approx(500.0)
    assert by_h[54]["sem_chuva"]["p50"] == pytest.approx(500.0)
    assert by_h[48]["p10"] <= by_h[48]["p50"] <= by_h[48]["p90"]


def test_without_published_rain_the_main_line_stays_on_m1():
    bundle, rows = _bundle()
    for lead in model.RAIN_LEADS:
        rows[lead] = rows[lead].copy()
        rows[lead]["tem_prev_ecmwf"] = 0.0
    hours, rain_ok, reserva = forecast.hourly(bundle, rows, 500.0, "estavel")
    assert rain_ok is False
    assert reserva == "reserva sem chuva prevista"
    at_48 = hours[48]
    assert at_48["linha"] == "m1"
    assert at_48["p50"] == pytest.approx(548.0)
    assert at_48["sem_chuva"]["p50"] == pytest.approx(500.0)


def test_stale_reading_still_shows_the_forecast():
    bundle, rows = _bundle()
    when = pd.Timestamp("2026-12-08 15:00", tz="UTC")
    read = when - pd.Timedelta(hours=4)
    doc = forecast.document_from(bundle, when, 430.0, read, 4.0, "estavel", rows, "dados atrasados")
    assert doc["aviso_atraso"] is True
    assert doc["horas"]
    assert doc["travessia"].startswith("Travessia ")
    page = panel.html_page(doc)
    assert "Dados atrasados" in page
    assert "Sem veredito" not in page
    assert "<svg" in page
    assert "Pico de cheia tende a sair alto." in page
    assert "Subida repentina por chuva forte pode chegar sem aviso." in page


def test_panel_shows_the_level_the_chance_and_the_limitations():
    bundle, rows = _bundle()
    when = pd.Timestamp("2026-12-08 15:00", tz="UTC")
    doc = forecast.document_from(bundle, when, 500.0, when - pd.Timedelta(hours=2), 2.0, "estavel", rows)
    page = panel.html_page(doc)
    assert 'id="aviso-atraso" class="alert" role="alert" hidden' in page
    assert "500 cm" in page
    assert "Travessia provável nas próximas 24 h" in page
    assert "data-lido=" in page
    assert all(f"<small>em {hour} h</small>" in page for hour in (6, 12, 24, 48, 72))
    assert "40199" in page
    assert "https://clima.rs.gov.br" in page
    assert "https://sace.sgb.gov.br/uruguai/" in page
    assert "Experimental, não oficial." in page
    assert "Pico de cheia tende a sair alto." in page
    assert "Subida repentina por chuva forte pode chegar sem aviso." in page
    assert ">800</text>" in page
    assert "se não chover" in page


def test_climars_time_is_brasilia_and_empty_alerts_stay_empty():
    stamp = climars.reading_time("08/12/2026 20:30:00")
    assert stamp == pd.Timestamp("2026-12-08 23:30", tz="UTC")
    assert climars.alert_lines({"alertas": []}) == []
    assert climars.alert_lines({"alertas": [{"titulo": "Chuva", "descricao": "Forte"}]})[0]["titulo"] == "Chuva"


def test_ledger_keeps_the_first_verdict_and_scores_it(tmp_path):
    path = tmp_path / "ledger.jsonl"
    emitted = "2026-06-01T00:00:00Z"
    stale = {"emitido_em": emitted, "veredito": False, "horas": []}
    fresh = {
        "emitido_em": emitted,
        "veredito": True,
        "cota_cm": 100.0,
        "horas": [{"h": 24, "linha": "m1", "p10": 90.0, "p50": 110.0, "p90": 130.0, "p800": 0.0, "p720": 0.1, "sem_chuva": None}],
    }
    assert verify.append(stale, path) is True
    assert verify.append(fresh, path) is True
    assert verify.append(fresh, path) is False
    saved = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(saved) == 1 and saved[0]["veredito"] is True
    target = pd.Timestamp("2026-06-02 00:00", tz="UTC")
    obs = pd.Series([120.0], index=pd.DatetimeIndex([target]))
    summary = verify.score(saved, obs, target)
    assert summary["janelas"]["30"]["24"]["n"] == 1
    assert summary["janelas"]["30"]["24"]["mae_cm"] == 10.0
    assert summary["janelas"]["30"]["24"]["mae_persistencia_cm"] == 20.0
    assert summary["janelas"]["30"]["24"]["cobertura_p10_p90"] == 1.0
    assert summary["janelas"]["30"]["48"]["n"] == 0
    board = verify.placar(saved, obs, target)
    assert set(board) == {"24"}
    assert board["24"]["erro_cm"] == 10.0 and board["24"]["na_faixa"] == 1.0 and board["24"]["passou"] is None
    assert board["24"]["pontos"] == [(target, 110.0, 90.0, 130.0)]
    page = verify.html_page(summary)
    assert '<td class="forte">10</td><td>20</td><td>100%</td>' in page
    assert "Experimental, não oficial." in page
    assert summary["primeira_emissao"] == "31/05/2026"
    assert summary["livro_curto"] is True
    assert "600 a 1000 cm" in page
    assert "deu 43 cm em 24 h, contra 153 cm" in page


def test_live_features_match_the_frozen_table_on_a_past_hour():
    when = pd.Timestamp("2025-06-15 12:00", tz="UTC")
    base = emissions.build(when, when + pd.Timedelta(hours=1))
    assert len(base) == 1
    src = table.load_sources()
    rows = forecast.lead_rows(src, when, start=when - pd.Timedelta(days=40))
    dq = methods.foz_dq(base)
    frame = ladder.lead_frame(base, 24, dq[:, config.LEADS.index(24)])
    expected = frame.loc[when]
    skip = {c for c in expected.index if str(c).startswith("api")}
    for col in ladder.SETS["ecmwf"].columns(True, True):
        if col in skip:
            continue
        assert rows[24][col] == pytest.approx(float(expected[col]), abs=0.05, nan_ok=True)


def _hours(n=73):
    return [{"h": h, "p10": 400.0, "p50": 410.0 + h, "p90": 500.0, "p800": 0.0, "p720": 0.0, "sem_chuva": None}
            for h in range(n)]


def test_page_keeps_the_last_forecast_for_a_few_hours_and_says_from_when():
    good = {"emitido_em": "2026-12-21T12:00:00Z", "veredito": True, "horas": _hours(),
            "observado": [{"t": "2026-12-21T11:00:00Z", "cm": 409.0}]}
    empty = {"emitido_em": "2026-12-21T15:00:00Z", "veredito": False, "horas": [], "travessia": "", "cota_cm": 414.0,
             "observado": [{"t": "2026-12-21T14:30:00Z", "cm": 414.0}]}
    page = forecast.keep_last(empty, [good, empty])
    assert page["previsao_de"] == good["emitido_em"]
    assert page["horas"][0] == {**good["horas"][3], "h": 0} and page["horas"][-1]["h"] == 69
    assert [item["cm"] for item in page["observado"]] == [409.0, 414.0]
    assert "provável" in page["travessia"]
    assert empty["horas"] == [] and "previsao_de" not in empty
    late = {**empty, "emitido_em": "2026-12-21T19:00:00Z"}
    assert forecast.keep_last(late, [good]) is late
    assert forecast.keep_last(good, [good]) is good
