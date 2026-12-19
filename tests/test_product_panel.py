import json
import re

import pandas as pd
import pytest

from src.product import forecast, panel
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
    raw = re.search(r'<script type="application/json" id="dados-grafico">(.*?)</script>', page, re.S).group(1)
    return json.loads(raw.replace("<\\/", "</"))


def test_chart_has_axis_now_line_end_labels_and_hover_points():
    doc = _doc()
    page = panel.html_page(doc)
    assert page.count('<svg class="grafico"') == 2
    assert 'class="agora"' in page and ">agora</text>" in page
    assert ">cm</text>" in page
    for label in (">400</text>", ">500</text>", ">600</text>"):
        assert label in page
    last = doc["horas"][-1]
    assert f"com chuva prevista: {last['p50']:.0f} cm" in page
    assert f"sem chuva: {last['sem_chuva']['p50']:.0f} cm" in page
    data = _data(page)
    assert set(data) == {"estreito", "largo"}
    future = [p for p in data["largo"] if p[2].endswith(" h)")]
    assert len(future) == 73
    p72 = future[-1]
    assert p72[3] == f"Mediana: {last['p50']:.0f} cm"
    assert p72[4] == f"Faixa P10–P90: {last['p10']:.0f}–{last['p90']:.0f} cm"
    assert p72[5].startswith("Chance de passar de 800 cm: ")
    assert "ter 08/12" in page


def test_low_river_keeps_the_scale_on_the_data_and_flags_800_off_scale():
    doc = _doc(h0=250.0, observed=[240.0 + i * 0.1 for i in range(72)])
    for item in doc["horas"]:
        for key in ("p10", "p50", "p90"):
            item[key] = 250.0 + (item[key] - 500.0) * 0.2
        if item.get("sem_chuva"):
            item["sem_chuva"] = dict(item["sem_chuva"], p50=245.0)
    page = panel.html_page(doc)
    assert "acima da escala" in page
    assert ">800</text>" in page
    assert ">700</text>" not in page


def test_page_drops_the_internal_note_and_shortens_the_narrow_label():
    doc = _doc()
    doc["conferencia"] = {
        "ana_cm": 322.0,
        "ana_lida_em": "2026-12-11T23:00:00Z",
        "climars_cm": 322.0,
        "climars_lida_em": "2026-12-11T23:30:00Z",
        "diferenca_cm": 0.0,
    }
    page = panel.html_page(doc)
    assert "arquivo já gravado" not in page
    assert "74720000" not in page
    assert "contadas ao abrir" not in page
    assert "Mesma régua:" in page
    assert "Comparar com a cota que a régua mostrou depois" in page
    assert page.index("<svg") < page.index("Passar de 800") < page.index("<summary>Mais detalhes</summary>")
    assert page.index("<summary>Mais detalhes</summary>") < page.index(">Mediana</th>")
    assert page.index("<summary>Mais detalhes</summary>") < page.index("Mesma régua:")
    narrow = page.split('data-layout="estreito"', 1)[1].split("</svg>", 1)[0]
    wide = page.split('data-layout="largo"', 1)[1].split("</svg>", 1)[0]
    assert "com chuva prevista:" in wide
    assert "com chuva prevista:" not in narrow
    assert ">chuva:" in narrow


def test_high_river_paints_the_zone_above_800():
    doc = _doc(h0=760.0, observed=[700.0 + i for i in range(72)])
    page = panel.html_page(doc)
    assert 'fill="#fbe5e5"' in page
    assert "acima da escala" not in page
    assert "sombra" not in page
    assert ">paralisação</text>" in page


def test_page_without_hours_says_there_is_no_forecast():
    doc = _doc()
    doc["horas"], doc["travessia"] = [], ""
    page = panel.html_page(doc)
    assert "Sem previsão nesta hora" in page
    assert "Travessia incerta" not in page
    assert "não responderam nesta hora" in page
