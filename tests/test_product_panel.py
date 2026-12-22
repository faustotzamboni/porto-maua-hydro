import json
import re

import pandas as pd
import pytest

from src.product import forecast, history, panel
from tests.test_product_forecast import _bundle

WHEN = pd.Timestamp("2026-12-08 15:00", tz="UTC")


def _doc(h0: float = 500.0, observed: list[float] | None = None) -> dict:
    bundle, rows = _bundle()
    doc = forecast.document_from(bundle, WHEN, h0, WHEN - pd.Timedelta(hours=1), 1.0, "estavel", rows)
    levels = observed or [h0] * 72
    doc["observado"] = [{"t": (WHEN - pd.Timedelta(hours=len(levels) - i)).strftime("%Y-%m-%dT%H:%M:%SZ"), "cm": v}
                        for i, v in enumerate(levels)]
    return doc


def test_both_lines_mix_linearly_from_36_to_48_h():
    bundle, rows = _bundle()
    hours, _ok, _r = forecast.hourly(bundle, rows, 500.0, "estavel")
    by_h = {item["h"]: item for item in hours}
    assert by_h[36]["sem_chuva"] is None
    for hour in range(37, 48):
        w = (hour - 36) / 12
        assert by_h[hour]["p50"] == pytest.approx((1 - w) * by_h[36]["p50"] + w * by_h[48]["p50"], abs=0.051)
        dry = by_h[hour]["sem_chuva"]["p50"]
        assert dry == pytest.approx((1 - w) * by_h[36]["p50"] + w * by_h[48]["sem_chuva"]["p50"], abs=0.051)
    assert by_h[37]["sem_chuva"]["p50"] == pytest.approx(by_h[36]["p50"], abs=4.0)


def _data(page: str) -> dict:
    raw = re.search(r'<script type="application/json" id="dados">(.*?)</script>', page, re.S).group(1)
    return json.loads(raw.replace("<\\/", "</"))


def _placar(p50_at_crossing=440.0):
    t0 = pd.Timestamp("2026-12-14T00:00:00Z")
    peak = {"t": t0 + pd.Timedelta(hours=9), "obs": 1008.0, "p50": 990.0}
    return {"24": {"n": 2, "erro_cm": 76.4, "erro_igual_cm": 120.3, "na_faixa": 0.53, "pico": peak, "maior_previsto": 1184.0,
                   "passou": {"t": t0, "p50": p50_at_crossing},
                   "pontos": [(t0, 440.0, 400.0, 500.0), (peak["t"], 990.0, 900.0, 1100.0)]}}


def test_page_carries_every_forecast_hour_for_the_chart():
    doc = _doc()
    data = _data(panel.html_page(doc))
    assert len(data["prev"]) == len(doc["horas"]) == 73
    last, sent = doc["horas"][-1], data["prev"][-1]
    assert sent[:4] == [72, round(last["p10"]), round(last["p50"]), round(last["p90"])]
    assert sent[4] == last["p800"] and sent[5] == round(last["sem_chuva"]["p50"])
    assert data["prev"][1][5] is None or doc["horas"][1].get("sem_chuva")
    assert data["para"] == 800 and data["agora"][1] == doc["cota_cm"]
    seen = {data["obs"]["t0"] + i * 3600000: v for i, v in enumerate(data["obs"]["v"])}
    for item in doc["observado"]:
        t = pd.Timestamp(item["t"])
        if t.minute == 0:
            assert seen[int(t.timestamp() * 1000)] == round(item["cm"])


def test_answer_comes_first_and_the_method_last():
    page = panel.html_page(_doc(), series=_history(), placar=_placar())
    order = ['class="travessia"', 'id="previsao"', "Faixa provável", 'id="acertos"', 'id="historico"', 'id="sobre"', "Criado por"]
    places = [page.index(mark) for mark in order]
    assert places == sorted(places)


def test_table_uses_clock_time_in_brasilia():
    doc = _doc()
    page = panel.html_page(doc)
    target = (pd.Timestamp(doc["emitido_em"]) + pd.Timedelta(hours=24)).tz_convert("America/Sao_Paulo")
    assert f"{target:%d/%m}, {target.hour}h" in page and "<small>em 24 h</small>" in page
    assert "Chance de estar acima de 800" in page


def test_page_names_the_author_and_asks_nothing_from_outside():
    page = panel.html_page(_doc())
    assert '<meta name="author" content="Fausto Thomas Zamboni">' in page
    assert "Criado por Fausto Thomas Zamboni" in page
    assert "@" not in page.split("</style>")[1].split("<script")[0]
    assert "<script src" not in page and "@import" not in page and "url(" not in page


def test_level_above_800_talks_about_staying_above():
    doc = _doc(h0=860.0, observed=[700.0 + i for i in range(72)])
    page = panel.html_page(doc)
    assert "Está 60 cm acima dos 800 cm em que a balsa para." in page
    assert "Chance de o rio ainda estar acima de 800 cm" in page
    assert "Faltam" not in page


def test_scoreboard_tells_what_was_said_when_the_ferry_stopped():
    page = panel.html_page(_doc(), series=_history(), placar=_placar())
    assert "a previsão de 24 h antes dizia 440 cm" in page
    assert "O pico foi de 1008 cm, e o maior valor previsto, 1184 cm." in page
    assert "em 53% das horas; o esperado é 80%" in page
    assert _data(page)["placar"]["24"]["pts"][0][1:] == [440, 400, 500]


def _history():
    index = pd.date_range("2024-01-01", periods=24 * 40, freq="1h", tz="UTC")
    series = pd.Series(300.0, index=index)
    series.iloc[100:110] = 900.0
    series.iloc[150:160] = 950.0
    series.iloc[500:504] = 805.0
    return series


def test_floods_close_together_count_once():
    found = history.floods(_history())
    assert [(f["pico_cm"], f["horas"]) for f in found] == [(805.0, 4), (950.0, 20)]


def test_history_file_round_trip_and_daily_rewrite(tmp_path, monkeypatch):
    path = tmp_path / "historico.json"
    old = _history()
    old.iloc[5] = float("nan")
    history.dump(old, path)
    pd.testing.assert_series_equal(history.load(path), old, check_freq=False)
    disk = pd.Series([310.0, 311.0], index=[old.index[3], old.index[-1] + pd.Timedelta(hours=2)])
    monkeypatch.setattr(history.data, "ana_observed", lambda code: disk)
    before = path.read_bytes()
    joined = history.update(path)
    assert joined.iloc[3] == 310.0 and joined.iloc[-1] == 311.0 and pd.isna(joined.iloc[-2])
    assert joined.iloc[100] == 900.0
    assert path.read_bytes() != before
    saved = path.read_bytes()
    monkeypatch.setattr(history.data, "ana_observed", lambda code: disk.rename(lambda t: t + pd.Timedelta(hours=1)))
    history.update(path)
    assert path.read_bytes() == saved


def test_page_without_hours_says_there_is_no_forecast():
    doc = _doc()
    doc["horas"], doc["travessia"] = [], ""
    page = panel.html_page(doc)
    assert "Sem previsão nesta hora" in page
    assert "Travessia incerta" not in page
    assert "não responderam nesta hora" in page
    assert "Os últimos dias" in page and "Os próximos três dias" not in page
